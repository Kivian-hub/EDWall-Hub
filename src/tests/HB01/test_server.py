import json
import secrets
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import pytest

from portable.build import ROUTE_MATRIX, render_hub, render_module, sample_project
from server.__main__ import HubServer
from server.store import Store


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


def request(server, method, path, *, body=None, cookie=None, origin=None):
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
