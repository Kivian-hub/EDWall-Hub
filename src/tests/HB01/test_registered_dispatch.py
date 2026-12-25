import json
from types import SimpleNamespace

import pytest

from server.registered_dispatch import DispatchError, RegisteredDispatch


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
    dispatcher = RegisteredDispatch(registry, registration(tmp_path), "x" * 24)
    return dispatcher, body


def test_registration_requires_a_literal_loopback_origin(tmp_path):
    with pytest.raises(ValueError, match="literal IPv4 loopback"):
        RegisteredDispatch(None, registration(tmp_path, "http://localhost:8766"), "x" * 24)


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
                    (200, {"status": "staged", "slot": "E16", "projectId": "NQ", "recipientId": "Handover",
                           "reference": body["reference"], "transferId": body["transferId"]})])
    monkeypatch.setattr(dispatcher, "receive", lambda *_: next(replies))
    with pytest.raises(DispatchError, match="receiver_registration_mismatch"):
        dispatcher.dispatch(body)
    with pytest.raises(DispatchError, match="invalid_receiver_receipt"):
        dispatcher.dispatch(body)
    assert dispatcher.dispatch(body)["status"] == "staged"
