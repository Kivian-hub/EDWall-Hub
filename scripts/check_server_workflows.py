"""Exercise local Hub routes on new training copies. Never use a working database."""
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import shutil
import subprocess
import sys
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "src/tests/HB01")]
from server.__main__ import HubServer
from server.intake import EXPECTED_PRODUCERS
from server.store import Store
from server.transfer import TRAINING_KIT
import test_ew02_route as live


def save(path, values):
    path.write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding="utf8")


def fingerprint(raw):
    return sha256(raw).hexdigest()


def prepare(folder):
    area = folder / "workspace"
    area.mkdir()
    bundle = area / "publication"
    shutil.copytree(TRAINING_KIT / "examples/baseline-complete", bundle)
    data = (bundle / "manifest.json").read_bytes()
    manifest = json.loads(data)
    ref = {k: manifest[k] for k in ("projectId", "revision", "packageId", "kind")}
    ref["manifestSha256"] = fingerprint(data)
    save(area / "inventory.json", dict(synthetic=True, projectId=ref["projectId"],
         packages=[dict(manifest="publication/manifest.json", reference=ref)],
         requiredRecipients=["South", "North"], slot="working", transferId="example",
         checkpoint=dict(active=ref, generation=4)))
    (area / "journal.ndjson").write_bytes(b"")
    source = dict(reference=ref, id="pump-01", document="PUMP-19", module="Audit", sourceRevision="R5",
                  fields=[dict(name="Pressure", value="14 bar", locator="PUMP-19 #7")])
    save(area / "source.json", source)
    entries = [dict(id=source["id"], tag="P-101", document=source["document"], module="Audit",
                    roles=["coordinator"], source=dict(file="source.json",
                    sha256=fingerprint((area / "source.json").read_bytes())))]
    save(area / "navigation.json", dict(synthetic=True, projectId=ref["projectId"],
         slices=[dict(reference=ref, records=entries)]))
    rows = []
    for i in range(16):
        row = dict(rowId=f"P-{i:02}", source="Standard", recipient="3D", profile="synthetic",
                   format="xlsx" if i % 2 else "csv", activeRevision="R2", historyLength=2,
                   activePackageId=f"Publication-{i}", hubReceiptId=f"Receipt-{i}",
                   activeDataDigest=fingerprint(str(i).encode()))
        row["hubReceiptSha256"] = fingerprint(json.dumps(row, sort_keys=True).encode())
        rows.append(row)
    live.LEDGER = folder / "routes.json"
    save(live.LEDGER, dict(schemaVersion="ew02-hub-path-ledger-1", synthetic=True,
         rows=rows, summary=dict(rows=16, hubPass=16, hubCellsPass=64)))
    return area, ref, rows


@contextmanager
def launch(store, area, peer):
    with HubServer(store, 0, transfer_kit=TRAINING_KIT, baseline_workspace=area, ew02_ledger=live.LEDGER,
                   ew02_live_url=peer.url_template, ew04_status_ledger=ROOT / "fixtures/ew04-exchange-status-ledger.json") as hub:
        worker = Thread(target=hub.serve_forever, kwargs=dict(poll_interval=.03))
        worker.start()
        try:
            yield hub
        finally:
            hub.shutdown()
            worker.join()


def run(folder, language):
    folder.mkdir()
    password = token_urlsafe(32)
    store = Store(folder / "hub.db")
    for name in ("reader", "coordinator"):
        store.add_user(name, name, password)
    area, ref, rows = prepare(folder)
    inventory = {}
    receipts = {}
    events = []
    wire = []
    cookies = {}
    journal = {}

    def call(path, body=None, *, role="coordinator", status=200, disconnect=False):
        client = HTTPConnection("127.0.0.1", hub.server_port, timeout=15)
        headers = {"Origin": hub.origin, "Content-Type": "application/json"}
        if role in cookies:
            headers["Cookie"] = cookies[role]
        method = "POST" if body is not None else "GET"
        try:
            client.request(method, "/api/" + path, None if body is None else json.dumps(body), headers)
            response = client.getresponse()
            assert response.status == status, (path, response.status, status)
            entry = dict(path="/api/" + path.split("?")[0], status=response.status, method=method,
                         role=role, reference=response.getheader("X-Hub-Reference"))
            if path == "login":
                cookies[role] = response.getheader("Set-Cookie").split(";", 1)[0]
            elif body is not None:
                entry["submitted"] = body
            if disconnect:
                entry["discardedResponse"] = True
                wire.append(entry)
                response.close()
                return
            entry["response"] = json.loads(response.read())
            wire.append(entry)
            return entry["response"]
        finally:
            client.close()
            save(folder / "http.json", wire)

    def begin():
        for role in ("coordinator", "reader"):
            call("login", dict(user=role, password=password), role=role)

    def confirm(command, checks, denied=False):
        assert len(checks) >= 2 and all(a == b for a, b in checks.values()), (command, checks)
        row = wire[-1]
        name = f"http-{len(events):02}-{command}.json"
        proof = f"{folder.parent.name}/{language}/{name}"
        item = dict(method=row["method"], path=row["path"], role=row["role"], command=command, checks=checks,
                    channel="http", status=row["status"], outcome="denied" if denied else "effect", proof=proof)
        events.append(item)
        save(folder / name, dict(item, wire=row))

    def deny(path, command, body=None):
        data = call(path, body, role="reader", status=403)
        assert data["error"] in ("ACCESS_DENIED", "forbidden")
        confirm(command, {"readerBlocked": [403, wire[-1]["status"]],
                          "noData": [["error"], list(data)]}, True)

    def submit(kind, body, conflict):
        path = "intake/" + kind
        key = "assemble" if kind == "E29" else "submit"
        deny(path, key, body)
        call(path, body, disconnect=True)
        initial = call("intake")
        repeat = call(path, body)
        bucket = initial["baselines" if kind == "E29" else "inventories"]
        stored, = [item for item in bucket if item["kind"] == kind]
        assert stored == repeat
        if kind == "E29":
            assert len(stored["inputs"]) == 4
            values = ["baselineId", "revision", "projectId"]
        else:
            assert stored["payload"] == body
            values = ["packageId", "producer", "sha256"]
        confirm(key, {k: [body[k], repeat[k]] for k in values} |
                {"storedOnce": [1, sum(row["kind"] == kind for row in bucket)], "persisted": [stored, repeat]})
        reference = wire[-1]["reference"]
        call(path, conflict, status=409)
        failed = wire[-1]["reference"]
        assert reference and failed and failed != reference
        journal[kind] = (reference, failed)
        assert call("intake") == initial
        receipts[kind] = repeat

    with live.live3d() as peer:
        with launch(store, area, peer) as hub:
            begin()
            for kind, producer in EXPECTED_PRODUCERS.items():
                record = dict(projectId="Water", packageId=f"Book-{len(inventory)+1}", revision="R1",
                              sha256=fingerprint(producer.encode()), producer=producer)
                inventory[kind] = {k: v for k, v in record.items() if k != "producer"}
                submit(kind, record, dict(record, producer=producer, sha256="f"*64))
            request = dict(baselineId="Assembly-9", projectId="Water", revision="R1", refs=inventory)
            submit("E29", request, dict(request, refs={k:v for k,v in inventory.items() if k != "E25"}))
            deny("transfer", "refresh")
            deny("baselines", "recover", {})
            deny("registry", "toggle", dict(operation="one", module="Audit", revision=0, enabled=False))
            deny("ew02", "verify", live.claim_body(rows[0]))
            for row in rows:
                result = call("ew02", live.claim_body(row))
                assert result["verified"] and result["activeRevision"] == row["activeRevision"]
            expected = call("intake")
            assert len(peer.calls) == 16
            save(folder / "reference.json", dict(reference=journal["E26"][1], pin=ref))
            old = cookies.copy()
        with launch(Store(store.database), area, peer) as hub:
            assert call("workspace", status=401)["error"] == "sign_in_required"
            begin()
            assert old != cookies
            confirmed = call("intake", role="reader")
            assert confirmed == expected
            confirm("snapshot", {"publications": [4, len(confirmed["inventories"])],
                                  "baseline": [[receipts["E29"]], confirmed["baselines"]],
                                  "afterRestart": [expected, confirmed]})
            linked = set()
            for a, b in journal.values():
                entries = [call("support?reference=" + value)["entries"][0] for value in (a, b)]
                assert entries[0]["operation"] == entries[1]["operation"] != b
                assert entries[1]["reason"] == "conflict"
                assert call("support?reference=" + b, role="reader") == {"entries":[]}
                linked.add(entries[1]["operation"])
            assert len(linked) == 5
            command = ["node", str(Path(__file__).with_suffix(".cjs")), hub.origin, str(folder), language]
            result = subprocess.run(command, env={**os.environ, "TRAINING_LOGIN":password})
            save(folder / "browser.json", dict(command=command, exit=result.returncode))
            result.check_returncode()
            status = call("transfer")
            branch = status["recipients"]["handover-a"]
            assert branch["active"]["generation"] == 1
            assert sorted(branch["transfers"].values()) == ["applied","cancelled"]
            assert len(branch["receipts"]) == 2
            assert call("workspace")["revision"] == 1
            assert call("intake") == expected
            query = "?project={projectId}&package={packageId}&revision={revision}&digest={manifestSha256}".format(**ref)
            assert not call("navigation" + query + "&q=P-101", role="reader")["results"]
            assert call("navigation/source" + query + "&record=pump-01", role="reader", status=404)["error"] == "NOT_FOUND"
            data = call("support")
            save(folder / "journal.json", data)
        with launch(Store(store.database), area, peer) as hub:
            begin()
            assert call("transfer") == status
            assert call("workspace")["revision"] == 1
            assert call("support") == data
            assert call("baselines")["active"] == ref
            save(folder / "after-restart.json", dict(catalog=status, ledger=call("intake"), liveRequests=peer.calls))
        events.extend(json.loads((folder / "keyboard.json").read_bytes()))
        save(folder / "actions.json", events)
        print(language, len(events), "evidence records", len(wire), "HTTP requests", flush=True)
        return events


if __name__ == "__main__":
    dest = Path(sys.argv[1]).resolve()
    assert dest.is_relative_to(ROOT / ".local")
    dest.mkdir()
    save(dest / "actions.json", [item for language in ("en", "ru") for item in run(dest / language, language)])
