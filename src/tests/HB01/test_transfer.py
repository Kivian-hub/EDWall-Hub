import json
import shutil
import socket
import sys
import time
from contextlib import contextmanager
from threading import Thread

import pytest

from server.__main__ import HubServer
from server.store import Store
from server.transfer import (HISTORICAL_KIT, INVENTORY_SHA256, TRAINING_KIT as KIT,
                             training_contracts, verified_sources)
from test_server import accounts, login, request, serving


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


def test_original_pin_never_accepts_the_bundled_kit():
    assert INVENTORY_SHA256 == "3305a8a3c7b6670fa995a3c342a726cc23baee83c31c6dca88a8b6267f324b35"
    with pytest.raises(ValueError, match="published 0.1.0"):
        verified_sources(KIT)
    if HISTORICAL_KIT.exists():
        assert verified_sources(HISTORICAL_KIT) == HISTORICAL_KIT / "src"


@pytest.mark.parametrize("relative", [
    "SHA256SUMS", "src/edwall_contracts/transfer.py", "examples/baseline-complete/data/payload.json",
    "examples/au8/standard/files/data/native.xlsx", "src/unlisted.py",
])
def test_kit_corruption_and_unlisted_code_are_rejected(tmp_path, relative):
    copy = shutil.copytree(KIT, tmp_path / "kit")
    with (copy / relative).open("ab") as artifact:
        artifact.write(b"!")
    with pytest.raises(ValueError, match="inventory mismatch|Invalid kit member"):
        verified_sources(copy, training=True)


def test_foreign_contract_dependency_is_rejected(monkeypatch):
    monkeypatch.setitem(sys.modules, "edwall_contracts.profiles", sys.modules[__name__])
    with pytest.raises(ValueError, match="Import outside the pinned kit"):
        training_contracts()


def test_catalog_reads_pinned_synthetic_publication():
    from server.baselines import PublicationCatalog
    from server.transfer import as_reference

    source = KIT / "examples/baseline-complete"
    raw = (source / "manifest.json").read_bytes()
    _, package, _ = training_contracts()
    packet = package.inspect_package(raw, {"data/payload.json": (source / "data/payload.json").read_bytes()},
                                     project_id="HUB-TRAINING-02", purpose="E29", training=True)
    reference = as_reference(packet)
    catalog = PublicationCatalog(source.parent, packet.project_id, [
        {"reference": reference, "manifest": "baseline-complete/manifest.json"}])
    assert catalog.closure(reference) == (packet,)
    assert catalog.algorithms(reference) == ["check/1"]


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
        assert catalog["kit"] == KIT.name and catalog["projectId"] == "HUB-TRAINING-02"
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

        wrong = dict(packages["R1"], manifestSha256="0" * 64)
        assert send(command("stage", branches[0], "bad", reference=wrong), 409)["error"] == "REVISION_UNAVAILABLE"
        assert send(command("resolve", "other"), 403)["error"] == "ACCESS_DENIED"
        assert send(dict(command("resolve", branches[0]), projectId="other"), 403)["error"] == "ACCESS_DENIED"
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
