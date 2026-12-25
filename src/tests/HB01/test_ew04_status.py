import copy
import json
from contextlib import contextmanager
from pathlib import Path
from threading import Thread

import pytest

from server.__main__ import HubServer
from server.ew04 import Ew04Routes, validate_ledger
from test_server import accounts, login, request, serving


HUB = Path(__file__).resolve().parents[3]
LEDGER = HUB / ".local/checks/ew04-exchange-status/ew04-exchange-status-ledger.json"
if not LEDGER.is_file():
    # Tracked synthetic fixture lets a clean checkout exercise the EW-04 status tests.
    LEDGER = HUB / "fixtures/ew04-exchange-status-ledger.json"


@contextmanager
def ew04_serving(store, ledger=LEDGER):
    with HubServer(store, 0, ew04_status_ledger=ledger) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def ledger_data():
    if not LEDGER.is_file():
        pytest.skip("The EW-04 exchange-status training ledger is not present")
    return json.loads(LEDGER.read_text(encoding="utf-8"))


def test_ew04_route_is_off_without_ledger(accounts):
    store, password = accounts
    with serving(store) as server:
        cookie = login(server, "coordinator", password)
        assert request(server, "GET", "/api/ew04", cookie=cookie)[0] == 404
        view = json.loads(request(server, "GET", "/api/workspace", cookie=cookie)[1])
        assert view["ew04Enabled"] is False


def test_ew04_catalog_separates_dispatch_receipt_and_decision(accounts):
    store, password = accounts
    data = ledger_data()
    with ew04_serving(store) as server:
        assert request(server, "GET", "/api/ew04")[0] == 401
        cookie = login(server, "reader", password)
        status, raw, _ = request(server, "GET", "/api/ew04", cookie=cookie)
        assert status == 200
        view = json.loads(raw)
        assert view["training"] is True and view["scope"] == "training-structural"
        assert view["summary"] == {"transfers": 4, "dispatch": 2, "receipt": 2, "decision": 2, "returns": 2, "releases": 1, "responses": 1}
        transfer = view["transfers"][0]
        assert transfer["transferId"] == "EW04-E17-R3-3D-HANDOVER"
        assert set(transfer) == {"transferId", "projectId", "route", "packageId", "revision",
                                "dispatch", "receipt", "decision"}
        assert all(key not in transfer for key in ("state", "status", "outcome"))
        assert transfer["dispatch"] is not transfer["receipt"] is not transfer["decision"]
        assert transfer["dispatch"]["from"] == "3D" and transfer["dispatch"]["to"] == "Handover"
        assert transfer["dispatch"]["requestStatus"] == "ANSWERED"
        assert transfer["dispatch"]["manifestSha256"].startswith("b43a2191")
        assert transfer["receipt"]["id"] == "HO-EW04-E17-R3-ACCEPT-01"
        assert transfer["receipt"]["sha256"].startswith("dcbfb19a")
        assert transfer["receipt"]["closurePassed"] is True
        assert transfer["decision"]["value"] == "accepted-training-structural"
        assert transfer["decision"]["productAcceptance"] is False
        assert transfer["decision"]["publication"] is False
        assert data["transfers"][0]["dispatch"]["at"] == "2026-12-24T12:45:48Z"
        assert data["transfers"][0]["receipt"]["at"] == "2026-12-24T12:48:40Z"


def test_ew04_returns_are_training_requests_without_claimed_dispatch_receipt_or_decision(accounts):
    store, password = accounts
    with ew04_serving(store) as server:
        cookie = login(server, "reader", password)
        view = json.loads(request(server, "GET", "/api/ew04", cookie=cookie)[1])
        returns = [row for row in view["transfers"] if "returnRequest" in row]
        assert len(returns) == 2
        data = {row["transferId"]: row for row in returns}
        assert data["EW04-TRAINING-RETURN-DATA-01"]["route"] == "Handover → Audit"
        assert data["EW04-TRAINING-RETURN-MODEL-01"]["route"] == "Handover → 3D"
        for row in returns:
            assert row["dispatch"] is None and row["receipt"] is None and row["decision"] is None
            assert row["returnRequest"]["status"] == "open"
            assert row["returnRequest"]["dueAt"] == "2026-12-31T17:00:00Z"
        attribute = data["EW04-TRAINING-RETURN-DATA-01"]["returnRequest"]
        assert attribute["kind"] == "return-data"
        assert attribute["subject"] == {"kind": "attribute", "objectId": "EW04-TRAINING-OBJECT-01",
                                        "propertyId": "power"}
        assert attribute["responsibleId"] == "audit-training-owner"
        assert attribute["manifestSha256"].startswith("298313f4")
        model = data["EW04-TRAINING-RETURN-MODEL-01"]["returnRequest"]
        assert model["kind"] == "return-model"
        assert model["elementId"] == "G-EW04-TRAINING-01"
        assert model["savedViewId"] == "EW04-TRAINING-VIEW-01"
        assert model["snapshotId"] == "EW04-TRAINING-SNAPSHOT-01"
        assert model["responsibleId"] == "3d-training-owner"
        assert model["manifestSha256"].startswith("3d96c42c")


def test_ew04_r4_has_dispatch_receipt_decision_release_and_accepted_response(accounts):
    store, password = accounts
    with ew04_serving(store) as server:
        cookie = login(server, "reader", password)
        view = json.loads(request(server, "GET", "/api/ew04", cookie=cookie)[1])
        r4 = next(row for row in view["transfers"] if row["transferId"] == "EW04-E17-R4-3D-HANDOVER")
        assert set(r4) == {"transferId", "projectId", "route", "packageId", "revision",
                            "dispatch", "receipt", "decision", "release", "response"}
        assert r4["dispatch"]["manifestSha256"].startswith("5eb30adf")
        assert r4["dispatch"]["requestStatus"] == "ANSWERED"
        assert r4["receipt"]["id"] == "HO-EW04-E17-R4-ACCEPT-01"
        assert r4["receipt"]["sha256"].startswith("674096ea")
        assert r4["receipt"]["verifierChecks"] == 52 and r4["receipt"]["closurePassed"] is True
        assert r4["decision"]["value"] == "accepted-training-structural"
        assert r4["release"]["baseline"]["packageId"] == "HO-EW04-R4-BASELINE-TRAIN"
        assert r4["release"]["baseline"]["manifestSha256"].startswith("d2acce47")
        assert r4["release"]["set"]["packageId"] == "HO-EW04-R4-RELEASE-TRAIN-01"
        assert r4["release"]["set"]["manifestSha256"].startswith("9f691a4b")
        assert r4["release"]["compositionSha256"].startswith("f09b1a7a")
        assert r4["release"]["decisionId"] == "HO-EW04-R4-RELEASE-TRAIN-DECISION-02"
        assert r4["response"]["outcome"] == "accepted-training"
        assert r4["response"]["actorId"] == "synthetic-customer-EW04"
        assert r4["response"]["manifestSha256"].startswith("5cf458f8")


def test_ew04_absent_decision_stays_absent_after_receipt(accounts, tmp_path):
    store, password = accounts
    data = ledger_data()
    waiting = copy.deepcopy(data)
    waiting["transfers"][0]["decision"] = None
    assert validate_ledger(waiting) is waiting
    path = tmp_path / "waiting-ledger.json"
    path.write_text(json.dumps(waiting), encoding="utf-8")
    with ew04_serving(store, path) as server:
        cookie = login(server, "reader", password)
        view = json.loads(request(server, "GET", "/api/ew04", cookie=cookie)[1])
        assert view["summary"]["receipt"] == 2 and view["summary"]["decision"] == 1
        assert view["transfers"][0]["receipt"]["id"] == "HO-EW04-E17-R3-ACCEPT-01"
        assert view["transfers"][0]["decision"] is None


def test_ew04_absent_receipt_does_not_hide_dispatch(accounts, tmp_path):
    store, password = accounts
    data = ledger_data()
    sent_only = copy.deepcopy(data)
    sent_only["transfers"][0]["receipt"] = None
    sent_only["transfers"][0]["decision"] = None
    path = tmp_path / "sent-ledger.json"
    path.write_text(json.dumps(sent_only), encoding="utf-8")
    with ew04_serving(store, path) as server:
        cookie = login(server, "reader", password)
        view = json.loads(request(server, "GET", "/api/ew04", cookie=cookie)[1])
        assert view["summary"] == {"transfers": 4, "dispatch": 2, "receipt": 1, "decision": 1, "returns": 2, "releases": 1, "responses": 1}
        assert view["transfers"][0]["dispatch"]["requestStatus"] == "ANSWERED"


def test_ew04_ledger_rejects_a_merged_or_non_training_state():
    data = ledger_data()
    merged = copy.deepcopy(data)
    merged["transfers"][0]["state"] = "applied"
    with pytest.raises(ValueError, match="must not merge"):
        validate_ledger(merged)
    claimed = copy.deepcopy(data)
    claimed["transfers"][0]["decision"]["productAcceptance"] = True
    with pytest.raises(ValueError, match="cannot claim"):
        validate_ledger(claimed)
    not_training = copy.deepcopy(data)
    not_training["training"] = False
    with pytest.raises(ValueError, match="training"):
        validate_ledger(not_training)
    no_decision_key = copy.deepcopy(data)
    del no_decision_key["transfers"][0]["decision"]
    with pytest.raises(ValueError, match="separately"):
        validate_ledger(no_decision_key)
    bad_return = copy.deepcopy(data)
    bad_return["transfers"][1]["returnRequest"]["status"] = "pending"
    with pytest.raises(ValueError, match="return request status"):
        validate_ledger(bad_return)
    bad_response = copy.deepcopy(data)
    bad_response["transfers"][3]["response"]["outcome"] = "accepted"
    with pytest.raises(ValueError, match="training-only"):
        validate_ledger(bad_response)
    bad_release = copy.deepcopy(data)
    del bad_release["transfers"][3]["release"]["compositionSha256"]
    with pytest.raises(ValueError, match="release"):
        validate_ledger(bad_release)


def test_ew04_route_validates_ledger_at_startup(accounts, tmp_path):
    store, password = accounts
    data = ledger_data()
    broken = copy.deepcopy(data)
    broken["transfers"][0]["receipt"]["sha256"] = "not-a-digest"
    path = tmp_path / "broken-ledger.json"
    path.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(ValueError, match="digest"):
        HubServer(store, 0, ew04_status_ledger=path)
    with pytest.raises(ValueError):
        Ew04Routes(tmp_path / "absent-ledger.json")


def test_ew04_panel_enabled_in_workspace_and_page(accounts):
    store, password = accounts
    with ew04_serving(store) as server:
        reader = login(server, "reader", password)
        coordinator = login(server, "coordinator", password)
        view = json.loads(request(server, "GET", "/api/workspace", cookie=reader)[1])
        assert view["ew04Enabled"] is True
        page = request(server, "GET", "/", cookie=coordinator)[1]
        assert 'id="ew04-exchange-status"' in page and "function renderEw04" in page
        assert "Dispatch, receipt and the recipient" in page
        assert request(server, "GET", "/api/ew04", cookie=reader)[0] == 200
        assert request(server, "POST", "/api/ew04", body={}, cookie=coordinator)[0] == 404