"""Regression coverage for addressed EPC notices and chart denominators."""
import hashlib
from secrets import token_urlsafe

import pytest

from server import assignments, epc
from server.assignment_inventory import digest
from server.reports import summarize
from server.store import Forbidden, Store


def test_ratios_and_time_axis_use_values():
    rows = [dict(fields=dict(asOf=date, links=n, unproven=u)) for date, n, u in (
        ("2026-11-30", 100, 0), ("2026-09-30", 345, 0), ("2026-11-30", 242, 1))]
    groups = summarize(rows, "asOf", ["unprovenRate"])
    assert [g["group"] for g in groups] == ["2026-09-30", "2026-11-30"]
    assert [g["series"]["unprovenRate"]["value"] for g in groups] == [0, 1/342]
    assert summarize(rows, None, ["unprovenRate"])[0]["series"]["unprovenRate"]["value"] == 1/687
    assert summarize([dict(fields=dict(links=0, unproven=0))], None,
                     ["unprovenRate"])[0]["series"]["unprovenRate"]["value"] is None


def test_named_notice_and_applicability(tmp_path):
    store = Store(tmp_path / "example.sqlite3")
    for account, role in (("lead", "R05"), ("operator", "R17"), ("Local-R23", "R23"),
                          ("Local-R19", "R19"), ("Other", "R19")):
        store.add_user(account, role, token_urlsafe(20))
    for role in ("R21", "R22"):
        with pytest.raises(ValueError):
            store.add_user(role, role, token_urlsafe(20))

    def execute(who, **body):
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            return assignments.command(db, assignments.identity(db, who), dict(project="Local", **body))

    payload = b"%PDF-1.4\n% test\n"
    sha = hashlib.sha256(payload).hexdigest()
    path = tmp_path / "files" / (sha + ".pdf")
    path.parent.mkdir()
    path.write_bytes(payload)
    rows, proposals, pointers = [], [], {}
    keys = dict(recipient="Local-R19", binding=digest(["Local", sha]), pdfDigest=sha,
                sheetRevision="01", xMM=13320, pipe="P-02")
    for role in ("R23", "R19"):
        name = "Local-" + role
        uid = "Local-OP-17-" + role
        scope = dict(project="Local", organization="EPC", contract="C1", discipline="ME", module="M01",
                     package="OP-17", revision="00", status="approved", object_type="epc", object_id=uid)
        fields = dict(id=uid, revision="00", status="approved", epcCase="OP-17", recipientRole=role,
                      document="Local-EPC-0909-R00.pdf", exchange="09.09", **keys)
        rows.append(dict(scope=scope, fields=fields))
        pointers[role] = dict(generation=1, ref=digest(scope))
        rule = dict(scope=scope, fields=sorted(fields), actions=sorted(epc.permissions(role, "OP-17")))
        proposals.append(dict(account=name, role=role, grants=[rule]))
    catalog = dict(project="Local", authorities=["lead", "operator"], records=rows, proposals=proposals)
    stage = dict(previews=tmp_path / "previews")
    path.write_bytes(payload + b"x")
    with pytest.raises(ValueError):
        assignments.stage(store, catalog, **stage)
    path.write_bytes(payload)
    proposals[-1]["account"] = "Other"
    with pytest.raises(ValueError):
        assignments.stage(store, catalog, **stage)
    proposals[-1]["account"] = "Local-R19"
    approved = assignments.stage(store, catalog, **stage)
    for key in approved:
        execute("lead", action="authorize", proposal=key, reason="Checked")
        execute("operator", action="apply", proposal=key, reason="Checked")

    sender, receiver = pointers["R23"], pointers["R19"]
    fetch = dict(action="epcFile", revision="00", sha256=sha)
    with pytest.raises(Forbidden):
        execute("Local-R19", action="link", **receiver)
    with pytest.raises(Forbidden):
        execute("Local-R23", action="issueSheet", **sender, **keys)
    assert execute("Local-R23", **fetch, **sender) == payload
    delivery = execute("Local-R23", action="issueSheet", **sender, **keys)
    with pytest.raises(Forbidden):
        execute("Local-R19", action="acknowledgeSheet", **receiver, **keys)
    assert execute("Local-R19", **fetch, **receiver) == payload
    with pytest.raises(Forbidden):
        execute("Local-R19", action="acknowledgeSheet", **receiver, **dict(keys, xMM=13200))
    receipt = execute("Local-R19", action="acknowledgeSheet", **receiver, **keys)
    store = Store(tmp_path / "example.sqlite3")
    assert execute("Local-R19", action="acknowledgeSheet", **receiver, **keys) == receipt
    assert execute("Local-R23", action="epcHistory", **sender)["events"] == [delivery, receipt]
    execute("lead", action="revoke", proposal=approved[-1], reason="Closed")
    for epoch in (1, 2):
        with pytest.raises(Forbidden):
            execute("Local-R19", **fetch, **dict(receiver, generation=epoch))
