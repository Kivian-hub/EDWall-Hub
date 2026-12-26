import copy
import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest

from server.__main__ import HubServer
from test_server import accounts, login, request, serving


HUB = Path(__file__).resolve().parents[3]
LEDGER = HUB / ".local/checks/ew02-hub-path/hub-path-ledger.json"

@pytest.fixture(autouse=True)
def local_routes(tmp_path, monkeypatch):
    """Use the real kit when installed. Otherwise exercise HTTP using generated test rows."""
    if LEDGER.is_file():
        return
    from hashlib import sha256
    rows = []
    for number in range(1, 17):
        key = f"EW02-{number:02d}"
        row = dict(rowId=key, source="Standard", format="csv" if number % 2 else "xlsx",
                   profile="synthetic", recipient="3D", activeRevision="R1", historyLength=3,
                   activePackageId=f"test-{key}", hubReceiptId=f"ew02-hub-3d-{number}",
                   activeDataDigest=sha256(key.encode()).hexdigest())
        row["hubReceiptSha256"] = sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
        rows.append(row)
    path = tmp_path / "http-test-rows.json"
    path.write_text(json.dumps({"schemaVersion": "ew02-hub-path-ledger-1",
                               "synthetic": True, "rows": rows,
                               "summary": {"rows": 16, "hubPass": 16, "hubCellsPass": 64}}))
    monkeypatch.setitem(globals(), "LEDGER", path)


@contextmanager
def ew02_serving(store, live_url_template=None):
    with HubServer(store, 0, ew02_ledger=LEDGER, ew02_live_url=live_url_template) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def live_payload(row):
    return {"active": True, "activeRevision": row["activeRevision"],
            "activePackageId": row["activePackageId"], "activeDataDigest": row["activeDataDigest"]}


@contextmanager
def live3d():
    """Tiny loopback stand-in for GET /api/soma/active-revision."""
    rows = json.loads(LEDGER.read_text(encoding="utf-8"))["rows"]
    owner = SimpleNamespace(status=200, calls=[], payloads={})

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def do_GET(self):
            owner.calls.append(self.path)
            state = owner.payloads.get(self.path)
            if state is None:
                body = b'{"error":"NOT_FOUND"}'
                self.send_response(404)
            else:
                body = json.dumps(state).encode("utf-8")
                self.send_response(owner.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.owner = owner
    worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    worker.start()
    owner.payloads.update({"/projects/" + row["rowId"].lower() + "/api/soma/active-revision": live_payload(row)
                           for row in rows})
    owner.url_template = ("http://127.0.0.1:" + str(server.server_port)
                          + "/projects/{rowId}/api/soma/active-revision")
    try:
        yield owner
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def claim_body(row):
    return {"action": "verify_active_receipt", "rowId": row["rowId"],
            "receiptId": row["hubReceiptId"], "receiptSha256": row["hubReceiptSha256"],
            "activeRevision": row["activeRevision"], "activePackageId": row["activePackageId"],
            "activeDataDigest": row["activeDataDigest"]}


def test_ew02_route_is_off_without_ledger(accounts):
    store, password = accounts
    with serving(store) as server:
        cookie = login(server, "coordinator", password)
        assert request(server, "GET", "/api/ew02", cookie=cookie)[0] == 404


def test_ew02_catalog_requires_login_and_lists_16_hub_receipts(accounts):
    store, password = accounts
    with ew02_serving(store) as server:
        assert request(server, "GET", "/api/ew02")[0] == 401
        cookie = login(server, "reader", password)
        status, raw, _ = request(server, "GET", "/api/ew02", cookie=cookie)
        assert status == 200
        data = json.loads(raw)
        assert data["summary"]["rows"] == 16 and data["summary"]["hubPass"] == 16
        assert data["summary"]["hubCellsPass"] == 64
        assert len(data["rows"]) == 16
        row = data["rows"][0]
        assert row["hubReceiptId"].startswith("ew02-hub-3d-")
        assert row["activeRevision"] == "R1" and row["historyLength"] == 3
        assert len(row["hubReceiptSha256"]) == 64 and all(c in "0123456789abcdef" for c in row["hubReceiptSha256"])


def test_ew02_all_sixteen_active_receipts_verify_through_live_endpoint(accounts):
    store, password = accounts
    with live3d() as live, ew02_serving(store, live.url_template) as server:
        cookie = login(server, "coordinator", password)
        rows = json.loads(request(server, "GET", "/api/ew02", cookie=cookie)[1])["rows"]
        assert len(rows) == 16
        for row in rows:
            status, raw, _ = request(server, "POST", "/api/ew02", body=claim_body(row), cookie=cookie)
            assert status == 200, (row["rowId"], raw)
            result = json.loads(raw)
            assert result["verified"] is True and result["verifiedAgainst"] == "live-3d"
            assert result["activeRevision"] == "R1"
            assert result["activePackageId"] == row["activePackageId"]
            assert result["activeDataDigest"] == row["activeDataDigest"]
        assert len(live.calls) == 16
        assert all(call.endswith("/api/soma/active-revision") for call in live.calls)


def test_ew02_verify_rejects_wrong_receipt_or_active_revision(accounts):
    store, password = accounts
    with live3d() as live, ew02_serving(store, live.url_template) as server:
        cookie = login(server, "coordinator", password)
        row = json.loads(request(server, "GET", "/api/ew02", cookie=cookie)[1])["rows"][0]
        wrong_revision = dict(claim_body(row), activeRevision="R2")
        status, raw, _ = request(server, "POST", "/api/ew02", body=wrong_revision, cookie=cookie)
        assert status == 409 and json.loads(raw)["error"] == "ACTIVE_REVISION_MISMATCH"
        wrong_receipt = dict(claim_body(row), receiptSha256="0" * 64)
        status, raw, _ = request(server, "POST", "/api/ew02", body=wrong_receipt, cookie=cookie)
        assert status == 409 and json.loads(raw)["error"] == "RECEIPT_MISMATCH"
        status, raw, _ = request(server, "POST", "/api/ew02", body=dict(claim_body(row), rowId="EW02-99"), cookie=cookie)
        assert status == 404 and json.loads(raw)["error"] == "ROW_NOT_FOUND"
        status, raw, _ = request(server, "POST", "/api/ew02", body=dict(claim_body(row), extra=True), cookie=cookie)
        assert status == 400 and json.loads(raw)["error"] == "INVALID_REQUEST"


def test_ew02_verify_active_state_comes_from_live_endpoint_not_ledger(accounts):
    store, password = accounts
    with live3d() as live, ew02_serving(store, live.url_template) as server:
        cookie = login(server, "coordinator", password)
        row = json.loads(request(server, "GET", "/api/ew02", cookie=cookie)[1])["rows"][0]
        path = "/projects/" + row["rowId"].lower() + "/api/soma/active-revision"
        live.payloads[path] = {"active": True, "activeRevision": "R2",
                              "activePackageId": "live-package-from-3d", "activeDataDigest": "f" * 64}
        status, raw, _ = request(server, "POST", "/api/ew02", body=claim_body(row), cookie=cookie)
        assert status == 409 and json.loads(raw)["error"] == "ACTIVE_REVISION_MISMATCH"
        # HB-H1: an R1 receipt must not verify against a live R2 active revision
        # even when the caller mirrors the live revision fields.
        live_claim = dict(claim_body(row), activeRevision="R2", activePackageId="live-package-from-3d",
                          activeDataDigest="f" * 64)
        status, raw, _ = request(server, "POST", "/api/ew02", body=live_claim, cookie=cookie)
        assert status == 409 and json.loads(raw)["error"] == "ACTIVE_REVISION_MISMATCH"
        # The catalog ledger was not mutated by the live answer.
        assert json.loads(request(server, "GET", "/api/ew02", cookie=cookie)[1])["rows"][0]["activeRevision"] == "R1"


def test_ew02_verify_live_endpoint_errors(accounts):
    store, password = accounts
    with ew02_serving(store) as server:
        cookie = login(server, "coordinator", password)
        row = json.loads(request(server, "GET", "/api/ew02", cookie=cookie)[1])["rows"][0]
        status, raw, _ = request(server, "POST", "/api/ew02", body=claim_body(row), cookie=cookie)
        assert status == 503 and json.loads(raw)["error"] == "LIVE_ENDPOINT_UNAVAILABLE"
    with live3d() as live, ew02_serving(store, live.url_template) as server:
        cookie = login(server, "coordinator", password)
        row = json.loads(request(server, "GET", "/api/ew02", cookie=cookie)[1])["rows"][0]
        path = "/projects/" + row["rowId"].lower() + "/api/soma/active-revision"
        live.status = 500
        status, raw, _ = request(server, "POST", "/api/ew02", body=claim_body(row), cookie=cookie)
        assert status == 503 and json.loads(raw)["error"] == "LIVE_ENDPOINT_UNAVAILABLE"
        live.status = 200
        live.payloads[path] = {"active": False, "activeRevision": None, "activePackageId": None,
                              "activeDataDigest": None}
        status, raw, _ = request(server, "POST", "/api/ew02", body=claim_body(row), cookie=cookie)
        assert status == 409 and json.loads(raw)["error"] == "NO_ACTIVE_REVISION"
        live.payloads[path] = {"active": True, "activeRevision": "R1"}
        status, raw, _ = request(server, "POST", "/api/ew02", body=claim_body(row), cookie=cookie)
        assert status == 502 and json.loads(raw)["error"] == "LIVE_STATE_INVALID"


def test_ew02_verify_requires_coordinator_and_page_enables_panel(accounts):
    store, password = accounts
    with ew02_serving(store) as server:
        row = json.loads(request(server, "GET", "/api/ew02", cookie=login(server, "reader", password))[1])["rows"][0]
        reader = login(server, "reader", password)
        assert request(server, "POST", "/api/ew02", body=claim_body(row), cookie=reader)[0] == 403
        assert request(server, "POST", "/api/ew02", body=claim_body(row))[0] == 401
        coordinator = login(server, "coordinator", password)
        view = json.loads(request(server, "GET", "/api/workspace", cookie=coordinator)[1])
        assert view["ew02Enabled"] is True
        page = request(server, "GET", "/", cookie=coordinator)[1]
        assert 'id="ew02-route"' in page and "function renderEw02" in page

