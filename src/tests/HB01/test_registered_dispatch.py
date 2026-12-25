import json
from hashlib import sha256
from types import SimpleNamespace

import pytest

from server.registered_dispatch import DispatchError, RegisteredDispatch
from server.registered_receipts import RegisteredReceipts, canonical
from server.store import Store


def registration(tmp_path, origin="http://127.0.0.1:8766"):
    path = tmp_path / "receiver.json"
    path.write_text(json.dumps({
        "schema": "hub-handover-registration/1", "origin": origin, "projectId": "NQ",
        "scope": "commissioning", "policySha256": "a" * 64,
    }), encoding="utf-8")
    return path


def dispatch_case(tmp_path):
    pin = {"projectId": "NQ", "packageId": "NQ-E16", "revision": "R2",
           "kind": "validated", "manifestSha256": "c" * 64}
    baseline = {"sha256": "b" * 64, "inputs": {"E26": {
        "packageId": pin["packageId"], "revision": pin["revision"],
        "producer": "edwall-audit", "sha256": pin["manifestSha256"],
    }}}
    body = {"projectId": "NQ", "baselineId": "NQ-BASE", "baselineRevision": "R2",
            "baselineSha256": baseline["sha256"], "purpose": "E16", "reference": pin,
            "transferId": "tx-1", "requestId": "req-1", "envelope": {}, "parents": []}
    registry = SimpleNamespace(baseline=lambda *_: baseline)
    dispatcher = RegisteredDispatch(registry, RegisteredReceipts(Store(tmp_path / "hub.sqlite3")),
                                    registration(tmp_path), "x" * 24)
    return dispatcher, body


def test_registration_requires_a_literal_loopback_origin(tmp_path):
    with pytest.raises(ValueError, match="literal IPv4 loopback"):
        RegisteredDispatch(None, None, registration(tmp_path, "http://localhost:8766"), "x" * 24)


def test_dispatch_checks_both_pins_before_contacting_the_receiver(tmp_path, monkeypatch):
    dispatcher, body = dispatch_case(tmp_path)
    monkeypatch.setattr(dispatcher, "receive", lambda *_: pytest.fail("Receiver was contacted"))
    with pytest.raises(DispatchError, match="baseline_pin_mismatch"):
        dispatcher.dispatch(body | {"baselineSha256": "0" * 64})
    with pytest.raises(DispatchError, match="publication_pin_mismatch"):
        dispatcher.dispatch(body | {"reference": body["reference"] | {"revision": "R1"}})


def test_dispatch_requires_the_registered_policy_and_a_technical_receipt(tmp_path, monkeypatch):
    dispatcher, body = dispatch_case(tmp_path)
    descriptor = {"schema": "handover-local-receive/1", "projectId": "NQ", "scope": "commissioning",
                  "policySha256": "a" * 64, "syntheticOnly": True}
    replies = iter([(200, descriptor | {"policySha256": "0" * 64}), (200, descriptor),
                    (200, {"status": "applied"}), (200, descriptor),
                    (200, technical_receipt(body))])
    monkeypatch.setattr(dispatcher, "receive", lambda *_: next(replies))
    with pytest.raises(DispatchError, match="receiver_registration_mismatch"):
        dispatcher.dispatch(body)
    with pytest.raises(DispatchError, match="invalid_receiver_receipt"):
        dispatcher.dispatch(body)
    assert dispatcher.journal.page("NQ", "commissioning", None)["entries"] == []
    assert dispatcher.dispatch(body)["status"] == "staged"


def technical_receipt(body):
    return {"protocolVersion": "0.1.0", "status": "staged", "slot": "E16", "projectId": "NQ",
            "recipientId": "Handover", "reference": body["reference"], "transferId": body["transferId"],
            "requestId": body["requestId"], "actorId": "publisher", "recordedAt": "2026-12-25T15:30:00Z"}


def test_dispatch_journal_replays_once_and_rejects_changed_context(tmp_path, monkeypatch):
    dispatcher, body = dispatch_case(tmp_path)
    descriptor = {"schema": "handover-local-receive/1", "projectId": "NQ", "scope": "commissioning",
                  "policySha256": "a" * 64, "syntheticOnly": True}
    receipt = technical_receipt(body)
    monkeypatch.setattr(dispatcher, "receive", lambda method, *_: (200, descriptor if method == "GET" else receipt))
    assert dispatcher.dispatch(body) == receipt
    assert dispatcher.dispatch(body | {"requestId": "req-retry"}) == receipt
    journal = RegisteredReceipts(Store(tmp_path / "hub.sqlite3"))
    page = journal.page("NQ", "commissioning", None)
    assert len(page["entries"]) == 1 and page["entries"][0]["receipt"] == receipt
    assert journal.page("other", "commissioning", None)["entries"] == []
    assert journal.page("NQ", "other", None)["entries"] == []
    with pytest.raises(DispatchError, match="transfer_context_conflict"):
        dispatcher.dispatch(body | {"baselineRevision": "R3"})
    receipt = receipt | {"recordedAt": "2026-12-25T15:31:00Z"}
    with pytest.raises(DispatchError, match="transfer_receipt_conflict"):
        dispatcher.dispatch(body)
    assert journal.page("NQ", "commissioning", None) == page


def test_receipt_journal_pages_newest_first(tmp_path):
    dispatcher, body = dispatch_case(tmp_path)
    journal = dispatcher.journal
    context = {"baseline": {"id": "NQ-BASE", "revision": "R2", "sha256": body["baselineSha256"]},
               "producer": "edwall-audit", "reference": body["reference"], "purpose": "E16"}
    for i in range(51):
        receipt = technical_receipt(body | {"transferId": f"tx-{i}"})
        journal.record("NQ", "commissioning", receipt["transferId"], context, "a" * 64, receipt)
    first = journal.page("NQ", "commissioning", None)
    last = journal.page("NQ", "commissioning", int(first["nextBefore"]))
    assert len(first["entries"]) == 50 and first["entries"][0]["receipt"]["transferId"] == "tx-50"
    assert [e["receipt"]["transferId"] for e in last["entries"]] == ["tx-0"]
    assert last["nextBefore"] is None


def test_observe_activation_verifies_the_staged_reference_and_never_rewrites_it(tmp_path, monkeypatch):
    dispatcher, body = dispatch_case(tmp_path)
    dispatcher.read_session = "read" * 9
    receipt = technical_receipt(body)
    context = {"baseline": {"id": "NQ-BASE", "revision": "R2", "sha256": body["baselineSha256"]},
               "producer": "edwall-audit", "reference": body["reference"], "purpose": "E16"}
    dispatcher.journal.record("NQ", "commissioning", body["transferId"], context, "a" * 64, receipt)
    descriptor = {"schema": "handover-local-receive/1", "projectId": "NQ", "scope": "commissioning",
                  "policySha256": "a" * 64, "syntheticOnly": True}
    activation = receipt | {"status": "applied", "current": receipt["reference"], "previous": None,
                            "generation": 1, "operationId": "activation-1"}
    view = {"status": "staged", "receipt": None}

    def receive(method, wire=None, *, path, session):
        assert path == "/receive/status" and session == dispatcher.read_session
        if method == "GET":
            return 200, descriptor
        assert json.loads(wire) == {key: body[key] for key in ("transferId", "reference", "purpose")}
        return 200, view

    monkeypatch.setattr(dispatcher, "receive", receive)
    assert dispatcher.observe_activation(body["transferId"]) == {"state": "staged"}
    view = {"status": "applied", "receipt": activation | {"reference": receipt["reference"] | {"revision": "R1"}}}
    with pytest.raises(DispatchError, match="invalid_activation_receipt"):
        dispatcher.observe_activation(body["transferId"])
    view = {"status": "applied", "receipt": activation, "decisionReceipt": {"decision": "ignored"}}
    applied = dispatcher.observe_activation(body["transferId"])
    assert dispatcher.observe_activation(body["transferId"]) == applied
    assert applied["state"] == "applied" and applied["activation"]["receipt"] == activation
    view = {"status": "applied", "receipt": activation | {"operationId": "changed"}}
    with pytest.raises(DispatchError, match="activation_receipt_conflict"):
        dispatcher.observe_activation(body["transferId"])
    view = {"status": "staged", "receipt": None}
    with pytest.raises(DispatchError, match="activation_receipt_conflict"):
        dispatcher.observe_activation(body["transferId"])
    restarted = RegisteredReceipts(Store(tmp_path / "hub.sqlite3"))
    entry, = restarted.page("NQ", "commissioning", None)["entries"]
    assert entry["receipt"] == receipt and entry["activation"] == applied["activation"]


def test_customer_response_requires_the_recipient_release_hash_and_distinct_e30():
    release = {"releaseId": "NQ-E20", "releaseRevision": "R2", "baselineId": "NQ-BASE",
               "recipientId": "north-quay-owner", "packageSha256": "b" * 64}
    at = "2026-12-25T15:30:00Z"

    def evidence(response):
        digest = sha256(canonical(response).encode()).hexdigest()
        return {"requestId": "req-e21", "sha256": digest, "response": response,
                "acceptanceStatus": {"purpose": "E30", "transferId": "NQ-E20/R2", "requestId": "req-e21",
                                     "recipientId": "north-quay-owner", "status": "accepted", "sourceSha256": digest,
                                     "releaseId": "NQ-E20", "baselineId": "NQ-BASE", "recordedAt": at}}

    response = {"purpose": "E21", "subjectId": "NQ-E20", "actorId": "north-quay-owner", "outcome": "accepted",
                "packageSha256": release["packageSha256"], "notes": [], "recordedAt": at}
    verified = evidence(response)
    RegisteredDispatch.check_customer_response(verified, release)
    with pytest.raises(DispatchError, match="invalid_customer_response"):
        RegisteredDispatch.check_customer_response(evidence(response | {"actorId": "wrong-owner"}), release)
    with pytest.raises(DispatchError, match="invalid_customer_response"):
        RegisteredDispatch.check_customer_response(evidence(response | {"packageSha256": "c" * 64}), release)
    with pytest.raises(DispatchError, match="invalid_delivery_status"):
        RegisteredDispatch.check_customer_response(verified | {
            "acceptanceStatus": verified["acceptanceStatus"] | {"status": "prepared"}}, release)
