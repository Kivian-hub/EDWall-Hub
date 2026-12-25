import copy
import hashlib
import json
import shutil
from pathlib import Path

import pytest

try:
    from server.e26_inventory import (ContractError, InventoryError, read_wire, validate_inventory_details,
                                     verify_e26_inventory)
except ModuleNotFoundError as exc:
    if exc.name != "edwall_contracts":
        raise
    pytest.skip("optional edwall_contracts helper is not present in this clean checkout", allow_module_level=True)


HUB = Path(__file__).resolve().parents[3]
WIRE = HUB / ".local/checks/au8-e26-receive-02/input/au8-wire"
STANDARD = HUB / ".local/checks/au8-e26-receive-02/input/standard"
E26 = WIRE / "AU8-E26-01"
DEPENDENCIES = [WIRE / f"AU8-E{i:02d}-01" for i in (10, 11, 12, 13, 14, 15, 16, 22)] + [STANDARD]

pytestmark = pytest.mark.skipif(not E26.is_dir(), reason="The local AU8 E26 fixture is not present")


def test_e26_inventory_returns_training_structural_summary():
    summary = verify_e26_inventory(E26, DEPENDENCIES)
    assert summary["manifestSha256"] == "168c3c52f4f5821e3b59ba656df9597ce2ad4794d48511ff05cc9b049e26d59e"
    assert summary["payloadSha256"] == "2f841e7ca31689317c191ffced794c6c0509f6974f2d4669e5ad9180019caf3f"
    assert summary["profile"]["recipient"] == "Hub"
    assert summary["profile"]["state"] == "accepted"
    assert summary["counts"] == {"sourceRevisions": 4, "rules": 1, "profiles": 8,
                                 "resultHashes": 8, "limitations": 4, "agreedFacts": 2}
    assert summary["agreedFacts"] == {"values": 1, "links": 1}
    closure = summary["closure"]
    assert len(closure) == 7 and closure[-1]["packageId"] == "AU8-E26-01"
    assert {row["packageId"] for row in closure} == {
        "STD-2-L03-fixture", "AU8-E11-01", "AU8-E12-01", "AU8-E13-01",
        "AU8-E16-01", "AU8-E22-01", "AU8-E26-01"}


def test_e26_synthetic_input_requires_training_mode():
    with pytest.raises(ContractError) as error:
        read_wire(E26, training=False, purpose="E26")
    assert error.value.code == "ACCESS_DENIED"


def test_e26_rejects_tampered_payload_bytes(tmp_path):
    target = tmp_path / "AU8-E26-01"
    shutil.copytree(E26, target)
    payload = target / "files/data/payload.json"
    payload.write_bytes(payload.read_bytes() + b"\n")
    with pytest.raises(ContractError) as error:
        verify_e26_inventory(target, DEPENDENCIES)
    assert error.value.code == "DIGEST_MISMATCH"


def test_e26_rejects_unknown_agreed_value_reference():
    package = read_wire(E26, purpose="E26")
    dependencies = [read_wire(directory) for directory in DEPENDENCIES]
    payload = copy.deepcopy(package["payload"])
    payload["agreedFacts"][0]["decisionId"] = "DEC-999"
    with pytest.raises(InventoryError) as error:
        validate_inventory_details(package["manifest"], payload, dependencies)
    assert error.value.code == "AGREED_FACT_NOT_FOUND"


def test_e26_rejects_wrong_result_hash_reference():
    package = read_wire(E26, purpose="E26")
    dependencies = [read_wire(directory) for directory in DEPENDENCIES]
    payload = copy.deepcopy(package["payload"])
    payload["resultHashes"][0]["manifestSha256"] = "0" * 64
    with pytest.raises(InventoryError) as error:
        validate_inventory_details(package["manifest"], payload, dependencies)
    assert error.value.code == "REFERENCE_MISMATCH"


def test_e11_source_evidence_replaced_placeholders_and_matches_observations():
    source_path = HUB / ".local/checks/au8-e26-receive-02/input/e11-source-evidence.json"
    source_bytes = source_path.read_bytes()
    assert hashlib.sha256(source_bytes).hexdigest() == "95520141fc0107038dafddf34615d8900b6188497edc50ac8716a774012bfc50"
    records = json.loads(source_bytes)["records"]
    e11 = WIRE / "AU8-E11-01/files/data/payload.json"
    payload = json.loads(e11.read_text(encoding="utf-8"))
    observations = payload["observations"]
    assert len(observations) == len(records) == 8
    assert all(observation["evidence"]["fileSha256"] == hashlib.sha256(source_bytes).hexdigest()
               for observation in observations)
    assert [observation["evidence"]["locator"] for observation in observations] == [
        f"e11-source-evidence.json#/records/{i}" for i in range(8)]
    fields = ("kind", "objectId", "classId", "propertyId", "relationId", "targetId",
              "raw", "value", "unit", "status", "decisionId")
    assert all(tuple(observation.get(key) for key in fields) == tuple(record.get(key) for key in fields)
               for observation, record in zip(observations, records))
    assert all("a" * 64 not in path.read_text(encoding="utf-8")
               for path in WIRE.glob("*/files/data/payload.json"))
