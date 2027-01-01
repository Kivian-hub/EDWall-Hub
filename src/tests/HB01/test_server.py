import json
import sqlite3
import secrets
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import pytest

from portable.build import ROUTE_MATRIX, render_hub, render_module, sample_project
from server.__main__ import HubServer, command_options, main
from server.store import Forbidden, Store


def test_help_and_invalid_options_use_public_names(monkeypatch, capsys):
    for options, code, expected in [
        (["--help"], 0, "--exchange-ledger"),
        (["--ew02-live-url=bad"], 2, "--model-url requires --model-ledger"),
        (["--ct3-legacy", "--ct3-demo"], 2, "--historical-transfers"),
        (["--ew04-status-ledger"], 2, "--exchange-ledger"),
    ]:
        monkeypatch.setattr(sys, "argv", ["server", "serve", *options])
        with pytest.raises(SystemExit) as error:
            main()
        assert error.value.code == code
        captures = capsys.readouterr()
        text = captures.out + captures.err
        assert expected in text
        assert not any(term in text.lower() for term in ("ct-3", "ct3", "ew-0", "ew02", "ew04"))


def test_legacy_launchers_keep_options_and_values():
    original = ["--ct3-demo", "--ew02-ledger=model", "--ew04-status-ledger", "exchange",
                "--ew02-live-url=http://127.0.0.1/?id={rowId}", "--", "--ct3-legacy"]
    assert command_options(original) == [
        "--training-transfers", "--model-ledger=model", "--exchange-ledger", "exchange",
        "--model-url=http://127.0.0.1/?id={rowId}", "--", "--ct3-legacy"]


@contextmanager
def serving(store):
    with HubServer(store, 0) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def request(server, method, path, *, body=None, cookie=None, origin=None, account=None):
    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    try:
        headers = dict(account or {})
        if body is not None:
            headers.update({"Content-Type": "application/json", "Origin": origin or server.origin})
        if cookie:
            headers["Cookie"] = cookie
        connection.request(method, path, None if body is None else json.dumps(body), headers)
        response = connection.getresponse()
        raw = response.read().decode("utf-8")
        return response.status, raw, response.getheader("Set-Cookie")
    finally:
        connection.close()


@pytest.fixture
def accounts(tmp_path):
    store = Store(tmp_path / "hub.sqlite3")
    password = secrets.token_urlsafe(24)
    store.add_user("coordinator", "coordinator", password)
    store.add_user("reader", "reader", password)
    return store, password


def login(server, name, password):
    status, _, cookie = request(server, "POST", "/api/login", body={"user": name, "password": password})
    assert status == 200
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    return cookie.split(";", 1)[0]


def command(operation, revision, module="3D", enabled=True):
    return {"operation": operation, "revision": revision, "module": module, "enabled": enabled}


def test_organizations_keep_matching_users_operations_and_histories_separate(tmp_path):
    from urllib.parse import quote
    names = ("Завод 01", "Завод 02")
    stores = [Store(tmp_path / f"site-{i}.sqlite3", organization=org) for i, org in enumerate(names)]
    passwords = [secrets.token_urlsafe(24) for _ in names]
    for store, password in zip(stores, passwords):
        store.add_user("owner", "coordinator", password)
    with serving(stores[0]) as first, serving(stores[1]) as second:
        cookies = [login(server, "owner", pw) for server, pw in zip((first, second), passwords)]
        for i, server in enumerate((first, second)):
            other = 1-i
            valid = {"X-Hub-Account": "owner", "X-Hub-Role": "coordinator",
                     "X-Hub-Organization": quote(names[i])}
            stale = valid | {"X-Hub-Organization": quote(names[other])}
            status, raw, _ = request(server, "GET", "/api/workspace", cookie=cookies[i])
            assert status == 200 and json.loads(raw)["organization"] == names[i]
            assert request(server, "GET", "/api/support", cookie=cookies[other])[0] == 401
            assert request(server, "GET", "/api/support", cookie=cookies[i], account=stale)[0] == 403
            assert request(server, "POST", "/api/registry", cookie=cookies[i], account=stale,
                           body=command("same", 0))[0] == 403
            assert stores[i].workspace()["revision"] == 0
            assert request(server, "POST", "/api/registry", cookie=cookies[i], account=valid,
                           body=command("same", 0, module=("3D", "Handover")[i]))[0] == 200
            assert request(server, "POST", "/api/login", body=dict(user="owner", password=passwords[other]))[0] == 401
        ref = json.loads(request(first, "GET", "/api/support", cookie=cookies[0])[1])["entries"][0]["reference"]
        assert json.loads(request(second, "GET", "/api/support?reference="+ref, cookie=cookies[1])[1]) == {"entries":[]}
    for i, store in enumerate(stores):
        for wrong in (None, names[1-i], names[i].lower()):
            with pytest.raises(ValueError, match="organization"):
                Store(store.database, organization=wrong)
        restored = Store(store.database, organization=names[i]).workspace()
        assert restored["revision"] == 1
        assert ("3D" in restored["modules"]) == (i == 0)
        assert ("Handover" in restored["modules"]) == (i == 1)


def test_named_server_cannot_claim_a_preexisting_unnamed_store(tmp_path):
    path = tmp_path/"old.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE legacy (name TEXT)")
        db.execute("INSERT INTO legacy VALUES ('original')")
    with pytest.raises(ValueError, match="new database"):
        Store(path, organization="Test")
    old = Store(path)
    with old.connect() as db:
        assert db.execute("SELECT name FROM legacy").fetchall() == [("original",)]
    for invalid in ("Name ", "\n", "", "x"*97, 2):
        with pytest.raises(ValueError):
            Store(path, organization=invalid)
    with pytest.raises(ValueError, match="organization"):
        HubServer(path, 0, organization="Test")


def test_old_tab_cannot_end_a_new_account_session(accounts):
    store, password = accounts
    with serving(store) as server:
        cookie = login(server, "reader", password)
        stale = {"X-Hub-Account": "coordinator", "X-Hub-Role": "coordinator"}
        assert request(server, "POST", "/api/logout", body={}, cookie=cookie, account=stale)[0] == 403
        assert request(server, "GET", "/api/workspace", cookie=cookie)[0] == 200
        assert request(server, "POST", "/api/logout", body={}, cookie=cookie)[0] == 200
        assert request(server, "GET", "/api/workspace", cookie=cookie)[0] == 401


def test_support_publication_conflict_roundtrip(accounts):
    store, password = accounts
    body = dict(projectId="Private", revision="R1", packageId="Насос-7", producer="edwall-audit", sha256="1"*64)
    with serving(store) as server:
        cookie = login(server, "coordinator", password)
        for data, expected in ((body, 200), (dict(body, sha256="2"*64), 409), (dict(body, revision="R2"), 200)):
            assert request(server, "POST", "/api/intake/E26", body=data, cookie=cookie)[0] == expected
    with serving(Store(store.database)) as server:
        cookie = login(server, "coordinator", password)
        reader = login(server, "reader", password)
        entries = json.loads(request(server, "GET", "/api/support", cookie=cookie)[1])["entries"]
        assert [event["reason"] for event in entries] == ["registered", "conflict", "registered"]
        assert entries[1]["operation"] == entries[2]["operation"] != entries[0]["operation"]
        assert entries[1]["reference"] != entries[2]["reference"]
        query = "/api/support?reference=" + entries[1]["reference"]
        assert json.loads(request(server, "GET", query, cookie=cookie)[1])["entries"] == [entries[1]]
        assert json.loads(request(server, "GET", query, cookie=reader)[1])["entries"] == []
        with store.connect() as db:
            raw = repr(db.execute("SELECT * FROM support_events").fetchall())
            assert all(term not in raw for term in ("Private", "Насос-7", "edwall-audit", "coordinator"))


def test_support_is_private_and_linked_across_retries(accounts):
    store, password = accounts
    store.add_user("second", "coordinator", password)
    with serving(store) as server:
        def history(cookie, query="", expected=200):
            status, raw, _ = request(server, "GET", "/api/support" + query, cookie=cookie)
            assert status == expected
            assert all(value not in raw for value in (password, "Private", "hub_session", "coordinator", "reader"))
            return json.loads(raw).get("entries")

        owner = login(server, "coordinator", password)
        reader = login(server, "reader", password)
        second = login(server, "second", password)
        history(None, expected=401)
        history(reader, "?user=coordinator", 400)
        assert history(owner) == []
        body = command("Private-123", 0)
        for cookie, data, status in [(reader, body, 403), (owner, body, 200), (owner, body, 200),
                                     (owner, body | {"module": "Audit"}, 409),
                                     (owner, command("new", 0), 409),
                                     (owner, {"file": "C:/Private/Example.doc"}, 400)]:
            assert request(server, "POST", "/api/registry", body=data, cookie=cookie)[0] == status
        rows = history(owner)
        assert [r["reason"] for r in rows] == ["invalid", "changed", "conflict", "repeat", "saved"]
        assert len({r["reference"] for r in rows}) == 5
        assert len({r["operation"] for r in rows[-3:]}) == 1
        assert rows[1]["operation"] != rows[-1]["operation"]
        assert history(reader)[0]["reason"] == "access"
        assert len(history(reader)) == 1 and not history(second)
        query = "?reference=" + rows[-1]["reference"]
        assert history(owner, query) == [rows[-1]]
        assert history(second, query) == history(reader, query) == []
        assert store.workspace()["revision"] == 1
        with store.connect() as db:
            assert db.execute("SELECT count(*) FROM operations").fetchone() == (1,)
            assert "Private" not in repr(db.execute("SELECT * FROM support_events").fetchall())
            db.execute("UPDATE users SET role='reader' WHERE name='coordinator'")
        assert history(owner) == history(owner, query) == []
        request(server, "POST", "/api/logout", body={}, cookie=owner)
        history(owner, expected=401)
    with serving(Store(store.database)) as server:
        assert history(login(server, "reader", password))[0]["reason"] == "access"


def test_history_scope_retention_and_recreated_account(accounts):
    store, password = accounts
    principal = ("reader", "reader", ["synthetic", "site-a"])
    first = store.record_event(*principal, "send", "access", None)
    for _ in range(200):
        last = store.record_event(*principal, "send", "access", None)
    assert len(store.support(*principal)) == 200
    assert store.support(*principal)[0]["reference"] == last
    assert not store.support(*principal, first)
    assert not store.support("reader", "reader", ["synthetic", "site-b"], last)
    with pytest.raises(Forbidden):
        store.support("reader", "coordinator", principal[2])
    with store.connect() as db:
        db.execute("DELETE FROM users WHERE name='reader'")
    store.add_user("reader", "reader", password)
    assert not store.support(*principal)


def test_history_outage_does_not_duplicate_or_discard_a_receipt(accounts, monkeypatch):
    store, password = accounts
    def unavailable(*args):
        raise sqlite3.OperationalError("unavailable")
    with serving(store) as server:
        cookie = login(server, "coordinator", password)
        monkeypatch.setattr(store, "record_event", unavailable)
        replies = [request(server, "POST", "/api/registry", body=command("one", 0), cookie=cookie)
                   for _ in range(2)]
        assert replies[0][0] == 200 and replies[0] == replies[1]
        assert store.workspace()["revision"] == 1


def test_reused_name_does_not_transfer_a_live_session(accounts):
    store, password = accounts
    with serving(store) as server:
        old = login(server, "reader", password)
        with store.connect() as db:
            db.execute("DELETE FROM users WHERE name='reader'")
        store.add_user("reader", "coordinator", password)
        new = login(server, "reader", password)
        assert request(server, "POST", "/api/registry", body=command("new", 0), cookie=new)[0] == 200
        assert request(server, "GET", "/api/support", cookie=old)[0] == 401
        assert request(server, "POST", "/api/registry", body=command("old", 1), cookie=old)[0] == 401
        assert store.workspace()["revision"] == 1


def test_access_before_project_render_and_registry_write(accounts):
    store, password = accounts
    with serving(store) as server:
        status, page, _ = request(server, "GET", "/")
        assert status == 200 and "EPC-042" not in page
        for path in ("/api/workspace", "/Standard.html"):
            assert request(server, "GET", path)[0] == 401
        assert request(server, "POST", "/api/login", body={"user": "reader", "password": "wrong"})[0] == 401
        reader = login(server, "reader", password)
        assert request(server, "GET", "/Standard.html", cookie=reader)[0] == 200
        assert request(server, "GET", "/3D.html", cookie=reader)[0] == 404
        assert request(server, "POST", "/api/registry", body=command("reader-attempt", 0), cookie=reader)[0] == 403
        assert request(server, "POST", "/api/logout", body={}, cookie=reader)[0] == 200
        assert request(server, "GET", "/api/workspace", cookie=reader)[0] == 401
        coordinator = login(server, "coordinator", password)
        assert request(server, "POST", "/api/registry", body=command("origin-attempt", 0),
                       origin="http://127.0.0.1:1", cookie=coordinator)[0] == 403
        assert store.workspace()["revision"] == 0


def test_lost_reply_and_restart_replay_one_registry_operation(accounts):
    store, password = accounts
    operation = command("delivery-001", 0)
    with serving(store) as server:
        cookie = login(server, "coordinator", password)
        body = json.dumps(operation).encode("utf-8")
        head = (
            f"POST /api/registry HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\n"
            f"Origin: {server.origin}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n"
            f"Cookie: {cookie}\r\nConnection: close\r\n\r\n"
        ).encode("ascii")
        with socket.create_connection(("127.0.0.1", server.server_port), timeout=5) as connection:
            connection.sendall(head + body)
            connection.shutdown(socket.SHUT_WR)
        deadline = time.monotonic() + 5
        while store.workspace()["revision"] == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert store.workspace()["revision"] == 1
        status, prior_receipt, _ = request(server, "POST", "/api/registry", body=operation, cookie=cookie)
        assert status == 200 and json.loads(prior_receipt)["revision"] == 1
        assert request(server, "GET", "/3D.html", cookie=cookie)[0] == 200

    with serving(Store(store.database)) as restarted:
        assert request(restarted, "GET", "/api/workspace", cookie=cookie)[0] == 401
        cookie = login(restarted, "coordinator", password)
        status, receipt, _ = request(restarted, "POST", "/api/registry", body=operation, cookie=cookie)
        assert status == 200 and json.loads(receipt) == json.loads(prior_receipt)
        changed = command("delivery-001", 0, module="Handover")
        status, body, _ = request(restarted, "POST", "/api/registry", body=changed, cookie=cookie)
        assert status == 409 and json.loads(body)["error"] == "operation_conflict"
        assert request(restarted, "POST", "/api/registry", body=command("remove", 1, enabled=False), cookie=cookie)[0] == 200
        assert request(restarted, "GET", "/3D.html", cookie=cookie)[0] == 404


def test_two_coordinators_cannot_commit_against_same_revision(accounts):
    store, password = accounts
    store.add_user("second", "coordinator", password)
    with serving(store) as server, ThreadPoolExecutor(max_workers=2) as pool:
        first = login(server, "coordinator", password)
        second = login(server, "second", password)
        calls = [
            pool.submit(request, server, "POST", "/api/registry", body=command("first", 0), cookie=first),
            pool.submit(request, server, "POST", "/api/registry", body=command("second", 0, "Handover"), cookie=second),
        ]
        results = [call.result() for call in calls]
        assert sorted(result[0] for result in results) == [200, 409]
        assert json.loads(next(result[1] for result in results if result[0] == 409))["error"] == "revision_conflict"
        view = store.workspace()
        assert view["revision"] == 1
        assert set(view["modules"]) & {"3D", "Handover"} in ({"3D"}, {"Handover"})


def test_export_guidance_matches_pinned_contracts_and_both_builds():
    root = Path(__file__).resolve().parents[3]
    contracts = root.parent / "Contracts/src/edwall_contracts/routes-0.1.0.json"
    if contracts.is_file():
        assert ROUTE_MATRIX == json.loads(contracts.read_text(encoding="utf-8"))
    assert ROUTE_MATRIX["version"] == "0.1.0"
    assert {(row["sender"], row["receiver"], row["profile"], row["version"], fmt, row["supported"])
            for row in ROUTE_MATRIX["routes"] for fmt in row["formats"]} == {
        ("Standard", "3D", name, version, fmt, supported)
        for name, version, supported in (("standard", "1.1.0", True), ("synapse", "2.0.0", False))
        for fmt in ("csv", "xlsx")
    }
    modules = ("Standard", "Audit")
    for server in (None, {"role": "reader"}):
        built = render_hub(sample_project(modules), modules, server)
        assert json.dumps(ROUTE_MATRIX) in built
        assert 'id="compatibility-result" role="status"' in built
        if server is None:
            assert (root / "portable/EDWall.html").read_bytes() == built.encode()
            for module in modules:
                assert (root / "portable" / (module + ".html")).read_bytes() == render_module(module).encode()


def test_server_uses_shared_appearance_before_starting_the_workspace():
    modules = ("Standard", "Audit")
    page = render_hub(sample_project(modules), modules, {"role": "reader"})
    startup = page.index('byId("projects").disabled = true')
    assert page.index("const preferences = workspaceAppearance(") < startup
    assert "setTheme(" not in page[startup:]
    assert "render();\nrenderServerPanel();" in page[startup:]


def test_server_companion_link_uses_authenticated_home(accounts):
    store, password = accounts
    with serving(store) as server:
        cookie = login(server, "reader", password)
        for module in ("Standard", "Audit"):
            status, page, _ = request(server, "GET", "/" + module + ".html", cookie=cookie)
            assert status == 200 and 'back.href = "./?" + saved' in page
            status, home, _ = request(server, "GET", "/?project=EPC-042&revision=C04&operation=OP-042-008",
                                      cookie=cookie)
            assert status == 200 and "OP-042-008" in home
            assert 'back.href = "EDWall.html?" + saved' in render_module(module)


def test_only_workspace_allows_local_pdf_worker(accounts):
    store, password = accounts
    with serving(store) as server:
        cookie = login(server, "coordinator", password)
        for headers, expected in [({}, False), ({"Cookie": cookie}, True)]:
            client = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                client.request("GET", "/", headers=headers)
                response = client.getresponse()
                policy = response.getheader("Content-Security-Policy")
                assert response.status == 200 and "default-src 'none'" in policy
                assert ("worker-src blob:" in policy) == expected
                assert (b'id="hub-pdfs"' in response.read()) == expected
            finally:
                client.close()


def test_static_viewer_revalidation_does_not_cache_workspace(accounts):
    store, password = accounts
    with serving(store) as server:
        cookie = login(server, "reader", password)
        conn = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        def get(path, tag="", auth=cookie):
            conn.request("GET", path, headers={"Cookie": auth, "If-None-Match": tag})
            response = conn.getresponse()
            return response.status, response.read(), response.headers

        status, page, headers = get("/")
        assert status == 200 and headers["Cache-Control"] == "no-store"
        assert b"/assets/ocr-loader.js" in page and b"offline-ocr.js" not in page
        assert b"Tesseract.js-core" not in page and len(page) < 1_000_000
        for name in ("workspace.css", "pdf-reader.js", "offline-ocr.js"):
            path = "/assets/" + name
            status, data, headers = get(path)
            assert status == 200 and data and headers["Cache-Control"] == "private, no-cache"
            assert headers["ETag"]
            assert get(path, headers["ETag"])[:2] == (304, b"")
            assert get(path, headers["ETag"], "")[0] == 401
        assert get("/assets/hub.js")[0] == 404
        conn.close()
