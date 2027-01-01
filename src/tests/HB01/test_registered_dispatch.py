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


@pytest.mark.parametrize("recipients", [[], ["alice", "alice"], ["bob&other=alice"], ["bob", {}], "alice", None])
def test_address_book_refuses_ambiguous_destinations(tmp_path, recipients):
    path = registration(tmp_path)
    data = json.loads(path.read_bytes())
    data.update(schema="hub-handover-registration/2", recipients=recipients)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="registration"):
        RegisteredDispatch(None, None, path, "x" * 24)


def test_reconciliation_retries_only_an_unavailable_address(tmp_path, monkeypatch):
    path = registration(tmp_path)
    data = json.loads(path.read_bytes())
    data.update(schema="hub-handover-registration/2", recipients=["alice", "bob"])
    path.write_text(json.dumps(data))
    client = RegisteredDispatch(None, RegisteredReceipts(Store(tmp_path / "hub.sqlite3")), path,
                                "x" * 24, "y" * 24)
    called = []
    descriptor = {"schema": "handover-local-receive/1", "projectId": "NQ", "scope": "commissioning",
                  "policySha256": "a" * 64, "syntheticOnly": True}

    def receive(method, *, path, session, **kwargs):
        assert session == client.read_session and method == "GET"
        if path == "/receive/status":
            return 200, descriptor
        called.append(path)
        if len(called) == 1:
            raise DispatchError(502, "receiver_unavailable")
        return 200, dict(schema="handover-local-delivery/2", issue=None, decision=None, history=[],
                         documents=[], removed=[], events=[], withdrawn=False, viewed=False, received=False,
                         dispatched=False)

    monkeypatch.setattr(client, "receive", receive)
    assert client.observe_delivery()["recipients"] == {"alice": "unavailable", "bob": "awaiting_issue"}
    assert client.observe_delivery("alice")["recipients"] == {"alice": "awaiting_issue"}
    with pytest.raises(DispatchError, match="unregistered_recipient"):
        client.observe_delivery("mallory")
    assert called == ["/delivery?recipient=alice", "/delivery?recipient=bob", "/delivery?recipient=alice"]
    assert client.journal.deliveries("NQ", "commissioning") == []


def test_recipient_journal_rejects_regression_fork_and_retroactive_events(tmp_path):
    from server.registered_receipts import ReceiptConflict
    journal = RegisteredReceipts(Store(tmp_path / "hub.sqlite3"))
    def record(history):
        journal.record_chain("NQ", "commissioning", history)
    entry = dict(issue={"release": {"releaseId": "set", "recipientId": "alice"}}, events=["a"])
    record([entry])
    record([entry])
    next_item = entry | {"events": []}
    record([entry | {"events": ["a", "b"]}, next_item])
    for unexpected in ([entry], [entry, next_item], [entry | {"events": ["x", "b"]}, next_item],
                       [entry | {"events": ["a", "b", "c"]}, next_item]):
        with pytest.raises(ReceiptConflict):
            record(unexpected)
    record([entry | {"issue": {"release": {"releaseId": "set", "recipientId": "bob"}}}])
    saved = RegisteredReceipts(Store(tmp_path / "hub.sqlite3")).deliveries("NQ", "commissioning")
    assert len(saved) == 3 and sum(e["superseded"] for e in saved) == 1


def routed_case(tmp_path):
    from server.registered_routes import open_registration
    base, body = dispatch_case(tmp_path)
    config = dict(schema="hub-handover-registration/3", projectId="NQ", scope="commissioning", servers=[
        dict(recipient=name, origin=f"http://127.0.0.1:{port}", policySha256=pin * 64)
        for name, port, pin in (("North", 8701, "a"), ("South", 8702, "b"))])
    credentials = {"North": dict(stage="n"*32, read="N"*32), "South": dict(stage="s"*32, read="S"*32)}

    def start():
        return open_registration(base.registry, base.journal, config, None, None, credentials)
    return start, config, credentials, body | {"recipients": ["North", "South"]}


@pytest.mark.parametrize("bad", ["origin", "policySha256", "recipient", "read", "stage", "extra", "missing"])
def test_refuse_ambiguous_servers_and_sessions(tmp_path, bad):
    start, config, credentials, _ = routed_case(tmp_path)
    first, second = config["servers"]
    if bad in first:
        second[bad] = first[bad]
    elif bad == "extra":
        second["session"] = "x"*32
    elif bad == "missing":
        del credentials["North"]
    else:
        credentials["South"][bad] = credentials["North"]["read"]
    with pytest.raises(ValueError):
        start()


@pytest.mark.parametrize("field,value", [("origin", "http://127.0.0.1:9999"), ("policySha256", "f"*64),
                                        ("recipient", "West")])
def test_no_silent_remapping_after_restart(tmp_path, field, value):
    start, config, credentials, _ = routed_case(tmp_path)
    start()
    config["servers"][0][field] = value
    if field == "recipient":
        credentials[value] = credentials.pop("North")
    with pytest.raises(ValueError, match="assignments"):
        start()


def test_two_servers_unreachable_replay_and_exact_request_counts(tmp_path, monkeypatch):
    start, config, credentials, body = routed_case(tmp_path)
    group = start()
    calls = []
    offline = {"North"}

    def connect(group):
        for name, peer in group.peers.items():
            def receive(method, *args, who=name, **kw):
                calls.append((who, method))
                if who in offline:
                    raise DispatchError(502, "receiver_unavailable")
                if method == "GET":
                    return 200, dict(schema="handover-local-receive/1", projectId="NQ", scope=group.scope,
                                     syntheticOnly=True, policySha256=group.peers[who].policy_digest)
                return 200, technical_receipt(body)
            monkeypatch.setattr(peer, "receive", receive)
    connect(group)
    assert group.dispatch(body)["recipients"] == {"North": "unavailable", "South": "staged"}
    assert calls == [("North", "GET"), ("South", "GET"), ("South", "POST")]
    assert group.page(None)["pending"][0]["recipient"] == "North"
    assert group.page(None)["entries"][0]["recipient"] == "South"
    offline.clear()
    calls.clear()
    credentials["North"]["stage"] = "X"*32
    group = start()
    connect(group)
    with pytest.raises(DispatchError, match="transfer_not_in_journal"):
        group.observe_activation("tx-1", "North")
    with pytest.raises(DispatchError, match="transfer_context_conflict"):
        group.dispatch(body | {"parents": [1]})
    with pytest.raises(DispatchError, match="unregistered_recipient"):
        group.dispatch(body | {"recipients": ["North", "West"]})
    assert not calls
    assert group.retry("North", "tx-1") == {"recipients": {"North": "staged"}}
    assert group.dispatch(body | {"requestId": "second"})["recipients"] == {"North": "staged", "South": "staged"}
    assert calls == [("North", "GET"), ("North", "POST")]
    assert not group.page(None)["pending"]
    group.journal.PAGE_SIZE = 1
    newest = group.page(None)
    assert newest["entries"][0]["recipient"] == "North"
    assert group.page(int(newest["nextBefore"]))["entries"][0]["recipient"] == "South"
    with group.journal.store.connect() as db:
        assert db.execute("SELECT COUNT(*),COUNT(payload) FROM registered_outbox").fetchone() == (2, 0)
        dump = "".join(db.iterdump())
        assert all(token not in dump for cred in credentials.values() for token in cred.values())


def test_server_checks_bind_before_creating_database(tmp_path):
    from server.__main__ import HubServer
    with HubServer(tmp_path / "first.sqlite3", 0) as first:
        path = tmp_path / "second" / "hub.sqlite3"
        with pytest.raises(ValueError, match="local port is unavailable"):
            HubServer(path, first.server_port)
        assert not path.parent.exists()


def test_task_view_is_personal_closed_and_reauthorised(tmp_path):
    from server.store import Forbidden
    import secrets
    path = tmp_path / "hub.sqlite3"
    store = Store(path)
    for name in ("first", "second", "observer"):
        store.add_user(name, "reader" if name == "observer" else "coordinator", secrets.token_urlsafe(24))
    settings = {"version": 1, "filter": "overdue", "first": "due"}
    assert store.task_view("first", settings) == settings
    assert Store(path).task_view("first") == settings
    assert store.task_view("second") == dict(version=1, filter="all", first="action")
    for bad in ({"recipient": "secret"}, {"first": "untrusted"}, {"filter": "hidden"}, {"version": True}):
        with pytest.raises(ValueError):
            store.task_view("first", settings | bad)
    with store.connect() as db:
        db.execute("UPDATE users SET role='reader' WHERE name='first'")
    for user in ("first", "observer", "missing"):
        for change in (settings, None):
            with pytest.raises(Forbidden):
                store.task_view(user, change)


def test_racing_dispatch_and_restart_after_receipt_commit(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from server.registered_routes import digest
    start, config, credentials, body = routed_case(tmp_path)
    group = start()
    calls = []
    packet = {k: v for k, v in body.items() if k != "recipients"}
    for name, peer in group.peers.items():
        def receive(method, *args, who=name):
            calls.append((who, method))
            if method == "GET":
                return 200, dict(schema="handover-local-receive/1", projectId="NQ", scope=group.scope,
                                 syntheticOnly=True, policySha256=group.peers[who].policy_digest)
            return 200, technical_receipt(body)
        monkeypatch.setattr(peer, "receive", receive)
    with ThreadPoolExecutor(max_workers=6) as pool:
        for result in pool.map(group.dispatch, [body]*12):
            assert result["recipients"] == {"North": "staged", "South": "staged"}
    assert calls == [("North", "GET"), ("North", "POST"), ("South", "GET"), ("South", "POST")]
    # Simulate a commit of the signed-off receipt followed by a stop before cleanup.
    with group.journal.store.connect() as db:
        db.execute("UPDATE registered_outbox SET state='pending', payload=? WHERE digest=?",
                   (json.dumps(packet), digest(packet)))
        assert db.execute("SELECT COUNT(payload) FROM registered_outbox").fetchone() == (2,)
    resumed = start()
    assert resumed.dispatch(body) == result
    assert not resumed.page(None)["pending"]
    with group.journal.store.connect() as db:
        assert db.execute("SELECT COUNT(payload) FROM registered_outbox").fetchone() == (0,)


def test_ambiguous_delivery_and_denial_survive_restart(tmp_path, monkeypatch):
    start, _, _, body = routed_case(tmp_path)
    group = start()
    peer = group.peers["North"]
    def mismatched(method, *args):
        assert method == "GET"
        return 200, dict(schema="handover-local-receive/1", projectId="NQ", scope=group.scope,
                         syntheticOnly=True, policySha256="f"*64)
    monkeypatch.setattr(peer, "receive", mismatched)
    assert group.dispatch(body | {"recipients": ["North"]})["recipients"] == {"North": "conflict"}
    assert not group.page(None)["entries"]
    monkeypatch.setattr(peer, "receive", lambda *args, **kw: (403, {}))
    assert group.observe_delivery("North")["recipients"] == {"North": "denied"}
    resumed = start()
    def offline(*args, **kw):
        raise DispatchError(502, "receiver_unavailable")
    monkeypatch.setattr(resumed.peers["North"], "receive", offline)
    assert resumed.observe_delivery("North")["recipients"] == {"North": "denied"}
    assert resumed.deliveries() == {"deliveries": [], "recipients": {"North": "denied"}}


def test_engineer_grant_is_opt_in_and_bound_to_the_account_and_route(tmp_path):
    import secrets
    from server.store import Forbidden
    start, _, _, _ = routed_case(tmp_path)
    group = start()
    store = group.journal.store
    account = ("followup", "engineer", secrets.token_urlsafe(24))
    route = dict(project=group.project, scope=group.scope, recipient="North")
    for fields in ({}, route | {"project": "other"}, route | {"scope": "other"}, route | {"recipient": "other"}):
        with pytest.raises(ValueError):
            store.add_user(*account, **fields)
        assert store.role("followup") is None
    with pytest.raises(ValueError):
        store.add_user("wrong", "reader", account[2], **route)
    store.add_user(*account, **route)
    assert store.follow_up_partition("followup") == group.peers["North"].journal_key
    settings = dict(version=1, filter="blocked", first="due")
    assert store.task_view("followup", settings) == settings
    with store.connect() as db:
        db.execute("UPDATE users SET role='reader' WHERE name='followup'")
    with pytest.raises(Forbidden):
        store.follow_up_partition("followup")
    with store.connect() as db:
        db.execute("DELETE FROM users WHERE name='followup'")
    store.add_user(*account, **(route | {"recipient": "South"}))
    assert store.follow_up_partition("followup") == group.peers["South"].journal_key
    assert store.task_view("followup")["filter"] == "all"
    store.revoke_follow_up("followup")
    with pytest.raises(Forbidden):
        store.follow_up_partition("followup")
    with pytest.raises(Forbidden):
        store.task_view("followup")
    with pytest.raises(ValueError):
        store.revoke_follow_up("followup")


@pytest.mark.parametrize("state", ["issued", "customer_response", "withdrawn", "awaiting_issue",
                                   "denied", "unavailable", "conflict"])
def test_engineer_sees_only_open_documents_from_the_live_head(tmp_path, monkeypatch, state):
    start, _, _, _ = routed_case(tmp_path)
    group = start()
    calls = []
    open_item = dict(path="Pump.txt", status="pending", objectId="Pump", dueAt="2026-01-01T00:00:00Z",
                     obligation="Check rating")
    title = dict(releaseId="Pack", releaseRevision="R03", recipientId="North")
    returned = open_item | dict(path="Motor.txt", status="returned")

    def observe(name, *, on_issue):
        calls.append(name)
        if state == "issued":
            on_issue({"issue": {"release": title | {"files": ["private"]}},
                      "history": ["private"], "events": ["private"],
                      "documents": [open_item | {"basis": "private"}, returned,
                                    {"path": "private", "status": "approved"}]})
        return {"recipients": {name: state}}

    monkeypatch.setattr(group.peers["North"], "observe_delivery", observe)
    key = group.peers["North"].journal_key
    if state in ("denied", "unavailable", "conflict"):
        with pytest.raises(DispatchError) as blocked:
            group.assignments(key)
        assert blocked.value.status == (403 if state == "denied" else 503)
    else:
        visible = [dict(issue={"release": title}, documents=[open_item, returned])] if state == "issued" else []
        assert group.assignments(key) == dict(projectId="NQ", scope="commissioning", deliveries=visible)
    assert calls == ["North"]


def test_engineer_workspace_does_not_offer_module_pages(tmp_path):
    import secrets
    from test_intake_e25_e29 import _serving, _request, _login

    start, _, _, _ = routed_case(tmp_path)
    group = start()
    store = group.journal.store
    password = secrets.token_urlsafe(24)
    store.add_user("followup", "engineer", password, project=group.project, scope=group.scope, recipient="North")
    with _serving(store) as server:
        cookie = _login(server, "followup", password)
        status, workspace = _request(server, "GET", "/api/workspace", cookie=cookie)
        assert status == 200 and workspace["modules"] == []
        assert not any(m["demoEntry"] for m in workspace["project"]["modules"])
        for module in store.workspace()["modules"]:
            assert _request(server, "GET", f"/{module}.html", cookie=cookie)[0] == 403
