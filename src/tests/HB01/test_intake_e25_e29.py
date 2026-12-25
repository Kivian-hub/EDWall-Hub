import hashlib
import json
import secrets
from contextlib import contextmanager
from http.client import HTTPConnection
from threading import Thread

import pytest

from server.__main__ import HubServer
from server.intake import EXPECTED_PRODUCERS, IntakeStore
from server.store import Store


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _record(kind: str, *, project_id="proj-1", package_id=None, revision="rev-1", sha256=None, producer=None):
    return {
        "projectId": project_id,
        "packageId": package_id or f"pkg-{kind.lower()}",
        "revision": revision,
        "sha256": sha256 or _sha(f"{kind}:{project_id}:{revision}"),
        "producer": producer if producer is not None else EXPECTED_PRODUCERS[kind],
    }


def _refs_from(records):
    return {
        kind: {
            "projectId": rec["projectId"],
            "packageId": rec["packageId"],
            "revision": rec["revision"],
            "sha256": rec["sha256"],
        }
        for kind, rec in records.items()
    }


@contextmanager
def _serving(store):
    with HubServer(store, 0) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def _request(server, method, path, *, body=None, cookie=None, origin=None):
    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    try:
        headers = {}
        if body is not None:
            headers.update({"Content-Type": "application/json", "Origin": origin or server.origin})
        if cookie:
            headers["Cookie"] = cookie
        connection.request(method, path, None if body is None else json.dumps(body), headers)
        response = connection.getresponse()
        raw = response.read().decode("utf-8")
        return response.status, json.loads(raw)
    finally:
        connection.close()


def _login(server, name, password):
    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    try:
        connection.request(
            "POST",
            "/api/login",
            json.dumps({"user": name, "password": password}),
            {"Content-Type": "application/json", "Origin": server.origin},
        )
        response = connection.getresponse()
        response.read()
        assert response.status == 200
        return response.getheader("Set-Cookie").split(";", 1)[0]
    finally:
        connection.close()


@pytest.fixture
def intake_store(tmp_path):
    return IntakeStore(tmp_path / "hub.sqlite3")


@pytest.fixture
def accounts(tmp_path):
    store = Store(tmp_path / "hub.sqlite3")
    password = secrets.token_urlsafe(24)
    store.add_user("coordinator", "coordinator", password)
    store.add_user("reader", "reader", password)
    return store, password


def test_submit_all_kinds_and_snapshot(intake_store):
    records = {kind: _record(kind) for kind in ("E25", "E26", "E27", "E28")}
    for kind, rec in records.items():
        saved = intake_store.submit(kind, rec)
        assert saved["kind"] == kind
        assert saved["sha256"] == rec["sha256"]
        assert saved["producer"] == EXPECTED_PRODUCERS[kind]

    snap = intake_store.snapshot()
    assert [item["kind"] for item in snap["inventories"]] == ["E25", "E26", "E27", "E28"]
    assert snap["baselines"] == []


@pytest.mark.parametrize("kind", ["E25", "E26", "E27", "E28"])
def test_submit_rejects_wrong_producer(intake_store, kind):
    wrong = _record(kind, producer="edwall-other")
    with pytest.raises(ValueError, match="INVALID_PRODUCER"):
        intake_store.submit(kind, wrong)


def test_submit_validation_errors(intake_store):
    with pytest.raises(ValueError, match="INVALID_KIND"):
        intake_store.submit("E99", _record("E25"))
    with pytest.raises(ValueError, match="INVALID_SHA256"):
        intake_store.submit("E25", _record("E25", sha256="not-a-sha"))
    missing = _record("E25")
    del missing["packageId"]
    with pytest.raises(ValueError, match="INVALID_FIELD: packageId"):
        intake_store.submit("E25", missing)


def test_submit_idempotent_and_conflict(intake_store):
    rec = _record("E25")
    first = intake_store.submit("E25", rec)
    second = intake_store.submit("E25", dict(rec))
    assert second == first

    changed = _record("E25", sha256=_sha("different-bytes"))
    with pytest.raises(ValueError, match="IDEMPOTENCY_CONFLICT"):
        intake_store.submit("E25", changed)


def test_e29_blocks_when_input_missing_or_mismatched(intake_store):
    records = {kind: _record(kind) for kind in ("E25", "E26", "E27")}
    for kind, rec in records.items():
        intake_store.submit(kind, rec)

    with pytest.raises(ValueError, match=r"MISSING_BASELINE_INPUTS: E28"):
        intake_store.assemble_e29(
            baseline_id="bl-1",
            project_id="proj-1",
            revision="rev-1",
            refs=_refs_from(records),
        )

    records["E28"] = _record("E28")
    with pytest.raises(ValueError, match=r"MISSING_BASELINE_INPUTS: E28"):
        intake_store.assemble_e29(
            baseline_id="bl-1",
            project_id="proj-1",
            revision="rev-1",
            refs=_refs_from(records),
        )

    intake_store.submit("E28", records["E28"])
    bad_refs = _refs_from(records)
    bad_refs["E28"]["sha256"] = _sha("tampered")
    with pytest.raises(ValueError, match=r"MISSING_BASELINE_INPUTS: E28"):
        intake_store.assemble_e29(
            baseline_id="bl-1",
            project_id="proj-1",
            revision="rev-1",
            refs=bad_refs,
        )


def test_e29_assemble_idempotent_and_conflict(intake_store):
    records = {kind: _record(kind) for kind in ("E25", "E26", "E27", "E28")}
    for kind, rec in records.items():
        intake_store.submit(kind, rec)

    refs = _refs_from(records)
    first = intake_store.assemble_e29(
        baseline_id="bl-1",
        project_id="proj-1",
        revision="rev-1",
        refs=refs,
    )
    second = intake_store.assemble_e29(
        baseline_id="bl-1",
        project_id="proj-1",
        revision="rev-1",
        refs=refs,
    )
    assert second == first
    assert len(first["sha256"]) == 64
    assert set(first["inputs"]) == {"E25", "E26", "E27", "E28"}

    alt_e25 = _record("E25", package_id="pkg-e25-alt", sha256=_sha("alt-e25"))
    intake_store.submit("E25", alt_e25)
    alt_refs = dict(refs)
    alt_refs["E25"] = {
        "projectId": alt_e25["projectId"],
        "packageId": alt_e25["packageId"],
        "revision": alt_e25["revision"],
        "sha256": alt_e25["sha256"],
    }
    with pytest.raises(ValueError, match="IDEMPOTENCY_CONFLICT"):
        intake_store.assemble_e29(
            baseline_id="bl-1",
            project_id="proj-1",
            revision="rev-1",
            refs=alt_refs,
        )

    snap = intake_store.snapshot()
    assert len(snap["baselines"]) == 1
    assert snap["baselines"][0]["sha256"] == first["sha256"]


def test_http_routes_and_rbac(accounts):
    store, password = accounts
    records = {kind: _record(kind) for kind in ("E25", "E26", "E27", "E28")}
    with _serving(store) as server:
        assert _request(server, "GET", "/api/intake")[0] == 401
        assert _request(server, "POST", "/api/intake/E25", body=records["E25"])[0] == 401

        reader = _login(server, "reader", password)
        status, data = _request(server, "GET", "/api/intake", cookie=reader)
        assert status == 200 and data == {"inventories": [], "baselines": []}
        assert _request(server, "POST", "/api/intake/E25", body=records["E25"], cookie=reader)[0] == 403
        assert _request(
            server,
            "POST",
            "/api/intake/E29",
            body={"baselineId": "bl-1", "projectId": "proj-1", "revision": "rev-1", "refs": _refs_from(records)},
            cookie=reader,
        )[0] == 403

        coordinator = _login(server, "coordinator", password)
        status, err = _request(
            server, "POST", "/api/intake/E25", body=_record("E25", producer="bad"), cookie=coordinator
        )
        assert status == 400 and "INVALID_PRODUCER" in err["error"]

        for kind, rec in records.items():
            status, saved = _request(server, "POST", f"/api/intake/{kind}", body=rec, cookie=coordinator)
            assert status == 200 and saved["kind"] == kind

        conflict_rec = _record("E25", sha256=_sha("conflict"))
        status, err = _request(server, "POST", "/api/intake/E25", body=conflict_rec, cookie=coordinator)
        assert status == 409 and err["error"] == "IDEMPOTENCY_CONFLICT"

        partial_refs = {k: v for k, v in _refs_from(records).items() if k != "E28"}
        status, err = _request(
            server,
            "POST",
            "/api/intake/E29",
            body={"baselineId": "bl-1", "projectId": "proj-1", "revision": "rev-1", "refs": partial_refs},
            cookie=coordinator,
        )
        assert status == 409 and "MISSING_BASELINE_INPUTS: E28" in err["error"]

        status, baseline = _request(
            server,
            "POST",
            "/api/intake/E29",
            body={"baselineId": "bl-1", "projectId": "proj-1", "revision": "rev-1", "refs": _refs_from(records)},
            cookie=coordinator,
        )
        assert status == 200 and baseline["kind"] == "E29" and baseline["baselineId"] == "bl-1"

        status, snap = _request(server, "GET", "/api/intake", cookie=reader)
        assert status == 200
        assert len(snap["inventories"]) == 4
        assert len(snap["baselines"]) == 1
