"""Durable technical receipts from the registered Handover route."""

from hashlib import sha256
import json


class ReceiptConflict(ValueError):
    pass


def canonical(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def activation_evidence(receipt_json, policy_sha256):
    return {"receipt": json.loads(receipt_json), "receiptSha256": sha256(receipt_json.encode()).hexdigest(),
            "policySha256": policy_sha256}


class RegisteredReceipts:
    PAGE_SIZE = 50

    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS handover_stage_receipts (
                    sequence INTEGER PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    transfer_id TEXT NOT NULL,
                    context_json TEXT NOT NULL,
                    policy_sha256 TEXT NOT NULL,
                    receipt_json TEXT NOT NULL,
                    UNIQUE(project_id, transfer_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS handover_stage_receipts_by_scope
                ON handover_stage_receipts(project_id, scope, sequence)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS handover_activation_receipts (
                    stage_sequence INTEGER PRIMARY KEY REFERENCES handover_stage_receipts(sequence),
                    policy_sha256 TEXT NOT NULL,
                    receipt_json TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS handover_delivery_observations (
                    sequence INTEGER PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    release_id TEXT NOT NULL,
                    revision TEXT NOT NULL,
                    issue_json TEXT NOT NULL,
                    decision_json TEXT,
                    UNIQUE(project_id, scope, release_id, revision)
                )
            """)

    @staticmethod
    def existing(db, project_id, transfer_id):
        return db.execute("""
            SELECT scope, context_json, receipt_json FROM handover_stage_receipts
            WHERE project_id=? AND transfer_id=?
        """, (project_id, transfer_id)).fetchone()

    def check(self, project_id, scope, transfer_id, context):
        with self.store.connect() as db:
            row = self.existing(db, project_id, transfer_id)
        if row is not None and row[:2] != (scope, canonical(context)):
            raise ReceiptConflict("transfer_context_conflict")

    def record(self, project_id, scope, transfer_id, context, policy_sha256, receipt):
        pinned = canonical(context)
        value = canonical(receipt)
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self.existing(db, project_id, transfer_id)
            if row is not None:
                if row != (scope, pinned, value):
                    raise ReceiptConflict("transfer_receipt_conflict")
                return
            db.execute("""
                INSERT INTO handover_stage_receipts
                    (project_id, scope, transfer_id, context_json, policy_sha256, receipt_json)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (project_id, scope, transfer_id, pinned, policy_sha256, value))

    def staged(self, project_id, scope, transfer_id):
        with self.store.connect() as db:
            row = db.execute("""
                SELECT s.sequence, s.receipt_json, a.receipt_json
                FROM handover_stage_receipts s
                LEFT JOIN handover_activation_receipts a ON a.stage_sequence=s.sequence
                WHERE s.project_id=? AND s.scope=? AND s.transfer_id=?
            """, (project_id, scope, transfer_id)).fetchone()
        return None if row is None else (row[0], json.loads(row[1]), row[2] is not None)

    def record_activation(self, stage_sequence, policy_sha256, receipt):
        value = canonical(receipt)
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("""
                SELECT receipt_json, policy_sha256 FROM handover_activation_receipts WHERE stage_sequence=?
            """, (stage_sequence,)).fetchone()
            if previous is not None and previous[0] != value:
                raise ReceiptConflict("activation_receipt_conflict")
            if previous is None:
                db.execute("""
                    INSERT INTO handover_activation_receipts(stage_sequence, policy_sha256, receipt_json)
                    VALUES (?, ?, ?)
                """, (stage_sequence, policy_sha256, value))
        return activation_evidence(value, previous[1] if previous is not None else policy_sha256)

    def has_activations(self, project_id, scope, references):
        with self.store.connect() as db:
            return all(db.execute("""
                SELECT 1 FROM handover_stage_receipts s
                JOIN handover_activation_receipts a ON a.stage_sequence=s.sequence
                WHERE s.project_id=? AND s.scope=? AND json_extract(s.context_json,'$.purpose')=?
                  AND json_extract(s.context_json,'$.reference')=json(?)
                LIMIT 1
            """, (project_id, scope, flow, canonical(pin))).fetchone() is not None
                       for flow, pin in references.items())

    def record_delivery(self, project_id, scope, issue, decision):
        release = issue["release"]
        key = (project_id, scope, release["releaseId"], release["releaseRevision"])
        issued = canonical(issue)
        outcome = canonical(decision) if decision is not None else None
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("""
                SELECT issue_json, decision_json FROM handover_delivery_observations
                WHERE project_id=? AND scope=? AND release_id=? AND revision=?
            """, key).fetchone()
            if prior is None:
                db.execute("""
                    INSERT INTO handover_delivery_observations
                        (project_id, scope, release_id, revision, issue_json, decision_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (*key, issued, outcome))
            else:
                if prior[0] != issued or (prior[1] is not None and prior[1] != outcome):
                    raise ReceiptConflict("delivery_evidence_conflict")
                if prior[1] is None and outcome is not None:
                    db.execute("""
                        UPDATE handover_delivery_observations SET decision_json=?
                        WHERE project_id=? AND scope=? AND release_id=? AND revision=?
                    """, (outcome, *key))

    def deliveries(self, project_id, scope):
        with self.store.connect() as db:
            rows = db.execute("""
                SELECT issue_json, decision_json FROM handover_delivery_observations
                WHERE project_id=? AND scope=? ORDER BY sequence DESC LIMIT ?
            """, (project_id, scope, self.PAGE_SIZE)).fetchall()
        return [{"issue": json.loads(issue), "decision": json.loads(decision) if decision is not None else None}
                for issue, decision in rows]

    def page(self, project_id, scope, before):
        with self.store.connect() as db:
            rows = db.execute("""
                SELECT s.sequence, s.context_json, s.policy_sha256, s.receipt_json,
                       a.policy_sha256, a.receipt_json
                FROM handover_stage_receipts s
                LEFT JOIN handover_activation_receipts a ON a.stage_sequence=s.sequence
                WHERE s.project_id=? AND s.scope=? AND (? IS NULL OR s.sequence<?)
                ORDER BY s.sequence DESC LIMIT ?
            """, (project_id, scope, before, before, self.PAGE_SIZE + 1)).fetchall()
        entries = []
        for _, context, policy, receipt, activation_policy, activation in rows[:self.PAGE_SIZE]:
            pinned = json.loads(context)
            entry = {"baseline": pinned["baseline"], "producer": pinned["producer"],
                     "policySha256": policy, "receipt": json.loads(receipt),
                     "receiptSha256": sha256(receipt.encode()).hexdigest()}
            if activation is not None:
                entry["activation"] = activation_evidence(activation, activation_policy)
            entries.append(entry)
        return {"projectId": project_id, "scope": scope, "entries": entries,
                "nextBefore": str(rows[self.PAGE_SIZE - 1][0]) if len(rows) > self.PAGE_SIZE else None}
