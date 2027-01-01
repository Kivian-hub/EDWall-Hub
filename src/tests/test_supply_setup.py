"""Training operator preparation must not imply project opening or rights approval."""
import sys
from pathlib import Path

import pytest
from server import assignments
from server.store import Forbidden, Store

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"scripts"))


def test_prepare_local_requests_before_approval(tmp_path):
    import read_supply
    assert hasattr(read_supply, "draft")
    fields = dict(line="P-S001", supplier="V01", sourceId="P-T01", source="Supply / Deliveries",
                  id="P-S001", status="open", serial="01", revision="00", equipment="EQ01")
    scope = dict(project="P", organization="V01", contract="C1", discipline="ME", module="M01",
                 package="M01", revision="00", status="open", object_type="supply", object_id=fields["id"])
    duty = dict(fields, source="Supply / Obligations", code="PS", id="P-S001-PS", status="open")
    rows = [dict(scope=scope, fields=fields),
            dict(scope=dict(scope, object_type="obligation", object_id=duty["id"]), fields=duty)]
    catalog, names = read_supply.draft("P", rows, {"M01":"Pump"}, "a"*64)
    proposals = {i["account"]:i["grants"] for i in catalog["proposals"]}
    assert "P-R10-V02" not in names
    assert "P-R06" in names
    assert all(g["scope"]["discipline"]=="ME" for g in proposals["P-R06"])
    assert len(proposals["P-R10-V01"]) == 1
    assert "serial" not in proposals["P-R08"][0]["fields"]
    assert "serial" not in proposals["P-R05"][0]["fields"]
    assert {p["scope"]["object_type"] for p in proposals["P-R17"]} == {"service"}
    from secrets import token_urlsafe
    store = Store(tmp_path/"setup.sqlite3")
    for account,role in names.items():
        store.add_user(account,role,token_urlsafe(18))
    pending = assignments.stage(store,catalog)
    assert len(pending) == len(proposals)
    with store.connect() as db:
        for account in names:
            if account not in catalog["authorities"]:
                with pytest.raises(Forbidden):
                    assignments.command(db, assignments.identity(db,account), dict(action="menu"))
                continue
            menu = assignments.command(db, assignments.identity(db,account), dict(action="menu"))
            assert not menu["projects"]
            if account=="P-R05":
                assert not menu["plans"][0]["opening"]
    with pytest.raises(ValueError):
        read_supply.draft("OTHER",rows,{"M01":"Pump"},"a"*64)

def test_setup_cannot_overwrite_existing_server(tmp_path):
    import importlib.util
    assert importlib.util.find_spec("setup_supply") is not None
    from setup_supply import provision
    existing = tmp_path / "project.sqlite3"
    existing.write_bytes(b"previous installation")
    with pytest.raises(FileExistsError):
        provision(existing, {}, {})
    assert existing.read_bytes() == b"previous installation"


def test_setup_never_expects_pre_authorized_grants(tmp_path):
    import importlib.util
    assert importlib.util.find_spec("setup_supply") is not None
    from setup_supply import provision
    from read_supply import draft
    cat, people = draft("P", [], {"M01":"Pump"}, "0"*64)
    db = tmp_path/"first.sqlite3"
    logins = provision(db, cat, people)
    assert set(logins)==set(people) and len(set(logins.values()))==len(logins)
    st = Store(db)
    with st.connect() as conn:
        menu = assignments.command(conn,assignments.identity(conn,"P-R05"),dict(action="menu"))
        assert not menu["projects"] and not menu["plans"][0]["opening"]

def test_first_issue_does_not_present_later_passport_as_already_accepted():
    import read_supply
    assert hasattr(read_supply,"first_issue")
    original = dict(serial="SN-A", document="Passport_R01.pdf", passportRevision="01",
                    accepted="2026-10-03", reviewed="2026-10-02", currentSerial="SN-A",
                    editions="00 doc SN-B | 01 doc SN-A", queries="future answer",status="accepted",line="P-S01")
    first = read_supply.first_issue(original,["P-S01",None,None,None,None,"PS","00","2026-10-01",
                                               "Passport_R00.pdf",2,"SN-B"])
    assert first["serial"]=="SN-A" and first["currentSerial"]=="SN-B"
    assert not first["reviewed"] and not first["accepted"] and first["status"]=="open"
    assert "01.pdf" not in str(first) and "future answer" not in str(first)
    assert original["accepted"]=="2026-10-03"


def test_epc_pair_validation():
    from epc_source import compare_scans
    row = dict(id="Plant-CL-001", ids=["a", "b"], status="intersection")
    next_row = dict(row, ids=["b", "a"], status="clear")
    assert compare_scans("Plant", [row], [next_row]) == [
        dict(id=row["id"], guidA="a", guidB="b", before="intersection", after="clear")]
    for invalid in ([], [dict(next_row, ids=["a", "c"])], [next_row, next_row],
                    [dict(next_row, status="unresolved")], [dict(next_row, id="Elsewhere-CL-001")]):
        with pytest.raises(ValueError):
            compare_scans("Plant", [row], invalid)


def test_epc_upload_must_match_approved_digest():
    from epc_source import verify_upload
    from hashlib import sha256
    raw = b"%PDF-1.4\nexample"
    verify_upload(raw, sha256(raw).hexdigest())
    for data in (b"", b"%PDF-changed", b"not a pdf"):
        with pytest.raises(ValueError):
            verify_upload(data, sha256(raw).hexdigest())
