import json
import socket
import time
from pathlib import Path
from threading import Thread
from contextlib import contextmanager

import pytest

from server.__main__ import HubServer
from server.store import Store
from test_server import accounts, login, request, serving


KIT = Path(__file__).resolve().parents[3] / ".local/contracts/ct3-0.1.0"
ROUTE = "/api/transfer"


@contextmanager
def transfer_server(store):
    with HubServer(store, 0, transfer_kit=KIT) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def test_transfer_off_by_default(accounts):
    store, password = accounts
    with serving(store) as server:
        cookie = login(server, "coordinator", password)
        assert request(server, "GET", ROUTE, cookie=cookie)[0] == 404
        assert request(server, "POST", ROUTE, body={}, cookie=cookie)[0] == 404


def drop_reply(server, cookie, body):
    raw = json.dumps(body).encode()
    head = (
        f"POST {ROUTE} HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\nOrigin: {server.origin}\r\n"
        f"Cookie: {cookie}\r\nContent-Type: application/json\r\nContent-Length: {len(raw)}\r\nConnection: close\r\n\r\n"
    ).encode()
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=5) as connection:
        connection.sendall(head + raw)
        connection.shutdown(socket.SHUT_WR)


@pytest.mark.skipif(not KIT.is_dir(), reason="The optional pinned CT-3 kit is not installed")
def test_pinned_http_delivery_recovers_one_branch_after_restart(accounts):
    store, password = accounts
    with transfer_server(store) as server:
        coordinator = login(server, "coordinator", password)
        reader = login(server, "reader", password)
        assert request(server, "GET", ROUTE)[0] == 401
        assert request(server, "GET", ROUTE, cookie=reader)[0] == 403
        status, data, _ = request(server, "GET", ROUTE, cookie=coordinator)
        assert status == 200
        catalog = json.loads(data)
        packages = {p["revision"]: p for p in catalog["packages"]}
        branches = tuple(catalog["recipients"])

        def command(action, recipient, transfer=None, **extra):
            fields = dict(action=action, projectId=catalog["projectId"], recipientId=recipient, slot=catalog["slot"])
            if transfer is not None:
                fields["transferId"] = transfer
            return dict(fields, **extra)

        def send(body, code=200):
            status, raw, _ = request(server, "POST", ROUTE, body=body, cookie=coordinator)
            assert status == code, (body["action"], status, raw)
            return json.loads(raw)

        def activation(branch, revision, generation):
            key = f"{branch}-{revision}"
            return command("activate", branch, revision, idempotencyKey=key,
                           requestId=key, expectedGeneration=generation)

        for branch in branches:
            send(command("stage", branch, "R1", reference=packages["R1"]))
            assert send(activation(branch, "R1", 0))["generation"] == 1
            send(command("stage", branch, "R2", reference=packages["R2"]))
            assert send(command("preview", branch, "R2"))["generation"] == 1

        assert send(activation(branches[0], "R2", 1))["current"]["revision"] == "R2"
        assert send(activation(branches[1], "R2", 0), 409)["error"] == "STALE_REVISION"
        assert send(command("resolve", branches[1]))["active"]["revision"] == "R1"
        second = activation(branches[1], "R2", 1)
        drop_reply(server, coordinator, second)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and send(command("resolve", branches[1]))["generation"] == 1:
            time.sleep(0.02)
        assert send(command("resolve", branches[1]))["generation"] == 2
        receipt = send(command("status", branches[1], "R2"))["receipt"]
        assert receipt["current"]["revision"] == "R2"
        send(command("stage", branches[0], "cancellable", reference=packages["R1"]))
        cancelled = send(command("cancel", branches[0], "cancellable",
                                 requestId="cancel", idempotencyKey="cancel"))
        assert cancelled["status"] == "cancelled"
        assert send(command("resolve", branches[0]))["active"]["revision"] == "R2"
        assert request(server, "POST", ROUTE, body=second, cookie=reader)[0] == 403

    with transfer_server(Store(store.database)) as server:
        coordinator = login(server, "coordinator", password)
        status, raw, _ = request(server, "POST", ROUTE, body=dict(second, requestId="retry-after-restart"),
                                 cookie=coordinator)
        assert status == 200 and json.loads(raw) == receipt
        status, raw, _ = request(server, "GET", ROUTE, cookie=coordinator)
        assert status == 200
        journal = json.loads(raw)["recipients"]
        assert all(branch["active"]["generation"] == 2 for branch in journal.values())
        assert len(journal[branches[1]]["receipts"]) == 2
