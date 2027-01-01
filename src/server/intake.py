"""SQLite-backed E25-E28 inventory intake and live E29 baseline assembly."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3

EXPECTED_PRODUCERS = {
    "E25": "edwall-standard",
    "E26": "edwall-audit",
    "E27": "edwall-3d",
    "E28": "edwall-handover",
}
REQUIRED_KINDS = ("E25", "E26", "E27", "E28")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _require_str(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"INVALID_FIELD: {field}")
    return value


def _require_sha256(value, field="sha256"):
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValueError(f"INVALID_SHA256: {field}")
    return value.lower()


def _canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


class IntakeStore:
    """Persists E25-E28 inventory records and assembled E29 baselines in SQLite."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS intake_records (
                    kind TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    package_id TEXT NOT NULL,
                    revision TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    producer TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    PRIMARY KEY (kind, project_id, package_id, revision)
                );
                """
            )
            self._ensure_baselines(connection)

    @staticmethod
    def _ensure_baselines(connection):
        """Upgrade the original E29 key under the caller's write transaction."""
        info = connection.execute("PRAGMA table_info(assembled_baselines)").fetchall()
        key = tuple(row[1] for row in sorted(info, key=lambda row: row[5]) if row[5])
        if info:
            columns = ("baseline_id", "project_id", "revision", "sha256", "inputs_json", "recorded_at")
            if (tuple(row[1] for row in info) != columns
                    or any(row[2].upper() != "TEXT" or not row[3] for row in info)):
                raise ValueError("UNSUPPORTED_BASELINE_SCHEMA")
            if key == ("project_id", "baseline_id", "revision"):
                return
            if key != ("baseline_id", "revision"):
                raise ValueError("UNSUPPORTED_BASELINE_SCHEMA")
            # Retain the exact v1 rows for recovery. Never replace an existing archive.
            connection.execute("ALTER TABLE assembled_baselines RENAME TO assembled_baselines_v1")
        connection.execute("""
            CREATE TABLE assembled_baselines (
                baseline_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                revision TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                inputs_json TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                PRIMARY KEY (project_id, baseline_id, revision)
            )
        """)
        if info:
            connection.execute("""
                INSERT INTO assembled_baselines
                SELECT baseline_id, project_id, revision, sha256, inputs_json, recorded_at
                FROM assembled_baselines_v1
            """)

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def submit(self, kind, record):
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            return self.submit_in(connection, kind, record)

    @staticmethod
    def submit_in(connection, kind, record):
        """Use an existing authorization transaction for account-scoped intake."""
        if kind not in EXPECTED_PRODUCERS:
            raise ValueError(f"INVALID_KIND: {kind}")
        if not isinstance(record, dict):
            raise ValueError("INVALID_RECORD: expected object")
        project_id = _require_str(record.get("projectId"), "projectId")
        package_id = _require_str(record.get("packageId"), "packageId")
        revision = _require_str(record.get("revision"), "revision")
        sha256 = _require_sha256(record.get("sha256"))
        producer = _require_str(record.get("producer"), "producer")
        expected_producer = EXPECTED_PRODUCERS[kind]
        if producer != expected_producer:
            raise ValueError(f"INVALID_PRODUCER: expected {expected_producer} for {kind}")

        payload_json = _canonical_json(record)
        recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

        existing = connection.execute(
            """
            SELECT sha256, producer, payload_json, recorded_at
            FROM intake_records
            WHERE kind = ? AND project_id = ? AND package_id = ? AND revision = ?
            """,
            (kind, project_id, package_id, revision),
        ).fetchone()
        if existing is not None:
            # A declared source digest alone cannot establish equality of submitted metadata.
            if existing[0] != sha256 or existing[2] != payload_json:
                raise ValueError("IDEMPOTENCY_CONFLICT")
            return {
                "kind": kind,
                "projectId": project_id,
                "packageId": package_id,
                "revision": revision,
                "sha256": existing[0],
                "producer": existing[1],
                "payload": json.loads(existing[2]),
                "recordedAt": existing[3],
            }
        connection.execute(
            """
            INSERT INTO intake_records
                (kind, project_id, package_id, revision, sha256, producer, payload_json, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (kind, project_id, package_id, revision, sha256, producer, payload_json, recorded_at),
        )
        return {
            "kind": kind,
            "projectId": project_id,
            "packageId": package_id,
            "revision": revision,
            "sha256": sha256,
            "producer": producer,
            "payload": json.loads(payload_json),
            "recordedAt": recorded_at,
        }

    def assemble_e29(self, *, baseline_id, project_id, revision, refs):
        baseline_id = _require_str(baseline_id, "baselineId")
        project_id = _require_str(project_id, "projectId")
        revision = _require_str(revision, "revision")
        if not isinstance(refs, dict):
            raise ValueError("INVALID_REFS: expected object keyed by kind")

        missing = [kind for kind in REQUIRED_KINDS if kind not in refs]
        if missing:
            raise ValueError(f"MISSING_BASELINE_INPUTS: {','.join(missing)}")

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            pinned_inputs = {}
            missing_stored = []
            for kind in REQUIRED_KINDS:
                ref = refs[kind]
                if not isinstance(ref, dict):
                    raise ValueError(f"INVALID_REF: {kind}")
                ref_project = _require_str(ref.get("projectId"), f"{kind}.projectId")
                ref_package = _require_str(ref.get("packageId"), f"{kind}.packageId")
                ref_revision = _require_str(ref.get("revision"), f"{kind}.revision")
                ref_sha = _require_sha256(ref.get("sha256"), f"{kind}.sha256")
                if ref_project != project_id:
                    missing_stored.append(kind)
                    continue
                row = connection.execute(
                    """
                    SELECT sha256, producer
                    FROM intake_records
                    WHERE kind = ? AND project_id = ? AND package_id = ? AND revision = ?
                    """,
                    (kind, ref_project, ref_package, ref_revision),
                ).fetchone()
                if row is None or row[0] != ref_sha:
                    missing_stored.append(kind)
                    continue
                pinned_inputs[kind] = {
                    "kind": kind,
                    "projectId": ref_project,
                    "packageId": ref_package,
                    "revision": ref_revision,
                    "sha256": row[0],
                    "producer": row[1],
                }
            if missing_stored:
                raise ValueError(f"MISSING_BASELINE_INPUTS: {','.join(missing_stored)}")

            inputs_json = _canonical_json(pinned_inputs)
            canonical = _canonical_json(
                {
                    "baselineId": baseline_id,
                    "projectId": project_id,
                    "revision": revision,
                    "inputs": pinned_inputs,
                }
            )
            baseline_sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

            existing = connection.execute(
                """
                SELECT project_id, sha256, inputs_json, recorded_at
                FROM assembled_baselines
                WHERE project_id = ? AND baseline_id = ? AND revision = ?
                """,
                (project_id, baseline_id, revision),
            ).fetchone()
            if existing is not None:
                if existing[0] != project_id or existing[1] != baseline_sha:
                    raise ValueError("IDEMPOTENCY_CONFLICT")
                return {
                    "kind": "E29",
                    "baselineId": baseline_id,
                    "projectId": existing[0],
                    "revision": revision,
                    "sha256": existing[1],
                    "inputs": json.loads(existing[2]),
                    "recordedAt": existing[3],
                }

            connection.execute(
                """
                INSERT INTO assembled_baselines
                    (baseline_id, project_id, revision, sha256, inputs_json, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (baseline_id, project_id, revision, baseline_sha, inputs_json, recorded_at),
            )
        return {
            "kind": "E29",
            "baselineId": baseline_id,
            "projectId": project_id,
            "revision": revision,
            "sha256": baseline_sha,
            "inputs": pinned_inputs,
            "recordedAt": recorded_at,
        }

    def baseline(self, project_id, baseline_id, revision):
        with self._connect() as connection:
            row = connection.execute(
                """SELECT sha256, inputs_json FROM assembled_baselines
                   WHERE project_id=? AND baseline_id=? AND revision=?""",
                (project_id, baseline_id, revision),
            ).fetchone()
        return None if row is None else {"sha256": row[0], "inputs": json.loads(row[1])}

    def snapshot(self):
        with self._connect() as connection:
            inv_rows = connection.execute(
                """
                SELECT kind, project_id, package_id, revision, sha256, producer, payload_json, recorded_at
                FROM intake_records
                ORDER BY kind, project_id, package_id, revision
                """
            ).fetchall()
            base_rows = connection.execute(
                """
                SELECT baseline_id, project_id, revision, sha256, inputs_json, recorded_at
                FROM assembled_baselines
                ORDER BY baseline_id, revision, project_id
                """
            ).fetchall()
        return {
            "inventories": [
                {
                    "kind": row[0],
                    "projectId": row[1],
                    "packageId": row[2],
                    "revision": row[3],
                    "sha256": row[4],
                    "producer": row[5],
                    "payload": json.loads(row[6]),
                    "recordedAt": row[7],
                }
                for row in inv_rows
            ],
            "baselines": [
                {
                    "kind": "E29",
                    "baselineId": row[0],
                    "projectId": row[1],
                    "revision": row[2],
                    "sha256": row[3],
                    "inputs": json.loads(row[4]),
                    "recordedAt": row[5],
                }
                for row in base_rows
            ],
        }
