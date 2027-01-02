"""Hub-owned decisions, issued views, filtered references and revocation."""
from secrets import token_urlsafe

import pytest

from server import assignments
from server.assignment_inventory import READS, digest
from server.reports import summarize
from server.store import Store, Forbidden, Conflict


def dashboard(key, supplier="A"):
    scope = dict(project="North", organization=supplier, contract="First", discipline="ME",
                 module="M01", package="Order", revision="01", status="approved",
                 object_type="dashboard", object_id=key)
    return dict(scope=scope, fields=dict(id=key, status="approved", supplier=supplier, internal="Private"))


def spec():
    return dict(name="Package", group="supplier", date="2026-11-30", kind="chart", query="", filters={})


def setup_catalog(store):
    for name, role in [("owner", "R05"), ("admin", "R17"), ("sender", "R05"), ("client", "R08")]:
        store.add_user(name, role, token_urlsafe(20))
    visible, hidden = dashboard("One"), dashboard("Two", "B")
    grant = dict(scope=visible["scope"], actions=sorted(READS), fields=["id", "status", "supplier"])
    catalog = dict(project="North", authorities=["admin", "owner"], records=[visible, hidden], proposals=[
        dict(account="sender", role="R08", create=["chart"],
             grants=[dict(grant, actions=grant["actions"] + ["distribute"])]),
        dict(account="client", role="R08", reports=[spec()], grants=[grant])])
    return catalog


def execute(store, account, **body):
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        return assignments.command(db, assignments.identity(db, account), dict({"project": "North"}, **body))


def approve(store, catalog):
    proposals = assignments.stage(store, catalog)
    assert proposals == assignments.stage(store, catalog)
    for key in proposals:
        arguments = dict(proposal=key, reason="Reviewed")
        with pytest.raises(Forbidden):
            execute(store, "admin", action="apply", **arguments)
        execute(store, "owner", action="authorize", **arguments)
        execute(store, "admin", action="apply", **arguments)
    return proposals


@pytest.fixture
def active(tmp_path):
    store = Store(tmp_path / "hub.sqlite3")
    catalog = setup_catalog(store)
    return store, catalog, approve(store, catalog)


def test_restricted_projection_and_replay(active):
    store, catalog, proposals = active
    assert execute(store, "client", generation=1, action="resources")["canSuggest"] is True
    visible, hidden = catalog["records"]
    ref = digest(visible["scope"])
    for action in ("count", "search", "filter", "suggest", "cache", "export"):
        result = execute(store, "client", generation=1, action=action, query="Two")
        assert not result.get("count") and not result.get("rows") and not result.get("suggestions")
    assert execute(store, "client", generation=1, action="count") == {"count": 1}
    for invalid in (dict(ref=digest(hidden["scope"])), dict(ref=ref, fields=["internal"]),
                    dict(ref=ref, project="South")):
        with pytest.raises(Forbidden):
            execute(store, "client", generation=1, action="link", **invalid)
    operation = dict(generation=1, action="background", ref=ref)
    result = execute(store, "client", **operation)
    assert result == execute(store, "client", **operation)
    assert "internal" not in execute(store, "client", generation=1, action="collect", **result)
    execute(store, "owner", action="revoke", proposal=proposals[1], reason="Ended")
    for epoch in (1, 2):
        with pytest.raises(Forbidden):
            execute(store, "client", generation=epoch, action="collect", **result)


def test_issued_before_login_and_share_is_atomic(active):
    store, catalog, proposals = active
    choices = execute(store, "client", generation=1, action="views")
    assert not choices["create"] and len(choices["views"]) == 1 and choices["views"][0]["issued"]
    issued = choices["views"][0]["id"]
    assert execute(store, "client", generation=1, action="openView", id=issued)["publisher"]
    with pytest.raises(Forbidden):
        execute(store, "client", generation=1, action="saveView", spec=spec())
    key = execute(store, "sender", generation=1, action="saveView", spec=spec())["id"]
    with pytest.raises(Forbidden):
        execute(store, "sender", generation=1, action="shareView", recipients=["client", "admin"], id=key)
    assert choices == execute(store, "client", generation=1, action="views")
    execute(store, "sender", generation=1, action="shareView", recipients=["client"], id=key)
    ref = digest(catalog["records"][0]["scope"])
    source = dict(action="viewSource", id=key, ref=ref)
    assert execute(store, "client", generation=1, **source)["rows"][0]["fields"]["id"] == "One"
    with pytest.raises(Forbidden):
        execute(store, "client", generation=1, **source, filters={})
    execute(store, "owner", action="revoke", proposal=proposals[0], reason="Ended")
    assert execute(store, "client", generation=1, action="views") == choices
    for action in (source, dict(action="exportView", id=key), dict(action="openView", id=key)):
        with pytest.raises(Forbidden):
            execute(store, "client", generation=1, **action)


def test_conflicting_revision_is_atomic(active):
    store, catalog, proposals = active
    catalog["records"][0]["fields"]["status"] = "draft"
    with pytest.raises(ValueError):
        assignments.stage(store, catalog)
    catalog["records"][0]["fields"].update(status="approved", supplier="B")
    with pytest.raises(Conflict):
        assignments.stage(store, catalog)
    catalog["records"][0]["fields"]["supplier"] = "A"
    assert assignments.stage(store, catalog) == proposals


def test_ratios_use_sums_and_missing_denominators_stay_unknown():
    rows = [dict(fields=dict(checked=1, valid=0)), dict(fields=dict(checked=9, valid=8))]
    assert summarize(rows, None)[0]["validity"] == .8
    assert summarize([dict(fields=dict(checked=2))], None)[0]["validity"] is None
    assert summarize([dict(fields=dict(checked=0, valid=0))], None)[0]["validity"] is None


def test_delivery_milestones_are_separate_from_obligations():
    from server.supply import totals
    rows = [dict(fields=dict(source="Supply / Deliveries", received="2026-09-30",
                             reviewed="2026-10-01", accepted="2026-11-03"))]
    for date, expected in [("2026-09-30", (1, 0, 0)), ("2026-10-31", (1, 1, 0)),
                           ("2026-11-30", (1, 1, 1))]:
        result = totals(rows, date)
        assert (result["received"], result["reviewed"], result["accepted"]) == expected
    obligation = dict(source="Supply / Obligations", received="2026-09-21", due="2026-09-25",
                      fulfilled="2026-10-01")
    late = totals([dict(fields=obligation)], "2026-09-30")
    assert late["received"] == late["overdue"] == 1 and late["lateCompletion"] == 0
    done = totals([dict(fields=obligation)], "2026-10-31")
    assert done["fulfilled"] == done["lateCompletion"] == 1 and done["outstanding"] == 0


def test_risk_requires_two_scoped_accounts_and_keeps_source(tmp_path):
    store = Store(tmp_path / "risk.sqlite3")
    cat = setup_catalog(store)
    cat["records"][0]["fields"]["risk"] = 1
    for proposal in cat["proposals"]:
        grant = proposal["grants"][0]
        grant["fields"] = [*grant["fields"], "risk"]
        grant["actions"].append("escalate")
    proposals = approve(store, cat)
    ref = digest(cat["records"][0]["scope"])
    common = dict(generation=1, ref=ref)
    source = execute(store, "client", action="card", **common)
    request = dict(**common, action="escalate", to="client", due="2026-10-31", reason="Needs review")
    item = execute(store, "sender", **request)
    assert execute(store, "sender", **request) == item
    choice = dict(**common, **item, action="allocate", due="2026-11-01", priority="high",
                  resource="Second reviewer", reason="Deadline")
    with pytest.raises(Forbidden):
        execute(store, "sender", **choice)
    assert execute(store, "client", **choice) == item
    assert execute(store, "client", **choice) == item
    assert execute(store, "client", action="card", **common) == source
    from server.assignment_inventory import stamp
    close = dict(**common, **item, action="closeRisk", parent=item["id"], date=stamp()[:10], reason="Checked")
    with pytest.raises(Forbidden):
        execute(store, "client", **close)
    first = execute(store, "sender", **close)
    assert first == execute(store, "sender", **close) and first["closed"]
    reopen = dict(close, action="reopenRisk", parent=first["id"], reason="New evidence")
    with pytest.raises(Forbidden):
        execute(store, "sender", **reopen)
    second = execute(store, "client", **reopen)
    assert not second["closed"]
    with pytest.raises(Forbidden):
        execute(store, "sender", **close)
    assert execute(store, "sender", action="riskHistory", **common)["tasks"][0]["changes"] == [first, second]
    execute(store, "owner", action="revoke", proposal=proposals[0], reason="Expired")
    assert execute(store, "client", action="riskHistory", **common) == {"tasks": []}
    with pytest.raises(Forbidden):
        execute(store, "client", **choice)


def test_r05_escalates_approved_risk_from_authorized_issue_without_risk_grant(tmp_path):
    store = Store(tmp_path / "risk-link.sqlite3")
    for name, role in [("owner", "R05"), ("admin", "R17"), ("sender", "R05"), ("client", "R08")]:
        store.add_user(name, role, token_urlsafe(20))

    def record(object_type, label, status, fields):
        scope = dict(project="North", organization="A", contract="First", discipline="ME",
                     module="M01", package="Order", revision="01", status=status,
                     object_type=object_type, object_id=label)
        return dict(scope=scope, fields=dict(id=label, status=status, **fields))

    issue = record("publication", "R05-issue", "review",
                   dict(originalId="H001", source="Issues", owner="R10", due="2026-10-31"))
    quality = record("publication", "R05-quality", "review",
                     dict(originalId="H002", source="Quality"))
    risk1 = record("dashboard", "H001", "approved",
                   dict(source="History / Risks", risk=1, due="2026-10-31"))
    risk2 = record("dashboard", "H002", "approved",
                   dict(source="History / Risks", risk=1, due="2026-11-01"))
    reads = sorted(READS)
    catalog = dict(project="North", authorities=["admin", "owner"],
                   records=[issue, quality, risk1, risk2], proposals=[
        dict(account="sender", role="R05", grants=[
            dict(scope=issue["scope"], actions=reads,
                 fields=["id", "status", "originalId", "source", "owner", "due"]),
            dict(scope=quality["scope"], actions=reads,
                 fields=["id", "status", "originalId", "source"]),
        ]),
        dict(account="client", role="R08", grants=[
            dict(scope=risk["scope"], actions=reads + ["escalate"],
                 fields=["id", "status", "risk", "due"])
            for risk in (risk1, risk2)
        ]),
    ])
    proposals = approve(store, catalog)
    issue_ref, risk1_ref, risk2_ref = (digest(item["scope"]) for item in (issue, risk1, risk2))

    resources = execute(store, "sender", action="resources", generation=1)
    assert resources["risks"] == []
    assert resources["riskLinks"] == [{"row": issue_ref, "risk": risk1_ref, "id": "H001"}]
    assert "riskLinks" not in execute(store, "client", action="resources", generation=1)
    with pytest.raises(Forbidden):
        execute(store, "sender", action="card", generation=1, ref=risk1_ref)
    with pytest.raises(Forbidden):
        execute(store, "sender", action="riskHistory", generation=1, ref=risk2_ref)
    with pytest.raises(Forbidden):
        execute(store, "sender", action="escalate", generation=1, ref=risk2_ref,
                to="client", due="2026-11-01", reason="Not linked")

    common = dict(generation=1, ref=risk1_ref)
    client = execute(store, "client", action="card", **common)
    request = dict(**common, action="escalate", to="client", due="2026-10-31",
                   reason="Blocks release")
    item = execute(store, "sender", **request)
    assert execute(store, "sender", **request) == item
    assert execute(store, "client", action="riskHistory", **common)["tasks"][0]["id"] == item["id"]
    assert execute(store, "sender", action="riskHistory", **common)["tasks"][0]["id"] == item["id"]
    choice = dict(**common, **item, action="allocate", due="2026-11-01", priority="high",
                  resource="Second reviewer", reason="Deadline")
    with pytest.raises(Forbidden):
        execute(store, "sender", **choice)
    with pytest.raises(Forbidden):
        execute(store, "client", action="escalate", to="client", due="2026-11-01", reason="Self")
    assert execute(store, "client", **choice) == item
    assert execute(store, "client", action="card", **common) == client

    from server.assignment_inventory import stamp
    close = dict(**common, **item, action="closeRisk", parent=item["id"],
                 date=stamp()[:10], reason="Checked")
    with pytest.raises(Forbidden):
        execute(store, "client", **close)
    first = execute(store, "sender", **close)
    reopen = dict(close, action="reopenRisk", parent=first["id"], reason="New evidence")
    with pytest.raises(Forbidden):
        execute(store, "sender", **reopen)
    second = execute(store, "client", **reopen)
    assert execute(store, "sender", action="riskHistory", **common)["tasks"][0]["changes"] == [first, second]
    assert execute(store, "client", action="card", **common) == client
    execute(store, "owner", action="revoke", proposal=proposals[0], reason="Ended")
    with pytest.raises(Forbidden):
        execute(store, "sender", action="riskHistory", generation=2, ref=risk1_ref)


def test_scoped_restore_needs_new_approval_and_application(active):
    store, catalog, proposals = active
    args = dict(proposal=proposals[1], reason="Rehearsal")
    old = execute(store, "client", action="views", generation=1)["views"][0]["id"]
    with pytest.raises(Forbidden):
        execute(store, "owner", action="restore", **args)
    execute(store, "owner", action="revoke", **args)
    for user in ["admin", "client"]:
        with pytest.raises(Forbidden):
            execute(store, user, action="restore", **args)
    with pytest.raises(Forbidden):
        execute(store, "owner", action="restore", **args, fields=["internal"])
    replacement = execute(store, "owner", action="restore", **args)["proposal"]
    with pytest.raises(Forbidden):
        execute(store, "owner", action="restore", **args)
    with pytest.raises(Forbidden):
        execute(store, "client", action="resources", generation=2)
    execute(store, "admin", action="apply", proposal=replacement, reason="Reviewed")
    for generation in (1, 2):
        with pytest.raises(Forbidden):
            execute(store, "client", action="exportView", generation=generation, id=old)
    current = execute(store, "client", action="views", generation=2)["views"]
    assert len(current) == 1 and current[0]["id"] != old
    rows = execute(store, "client", action="openView", generation=2, id=current[0]["id"])["rows"]
    assert [v["fields"]["id"] for v in rows] == ["One"]
    assert "internal" not in rows[0]["fields"]


def test_issue_age_is_not_additive():
    rows = [dict(fields=dict(age=n)) for n in (53, 56, 84)]
    total = summarize(rows, None, ["meanAge"])[0]
    assert total["meanAge"] == total["series"]["meanAge"]["value"] == 193 / 3
    assert "age" not in total["totals"]
    assert [g["group"] for g in summarize(rows, "age")] == ["53", "56", "84"]


def test_multiple_conditions_and_exact_saved_selection(active):
    store, _, _ = active
    view = dict(spec(), filters={"supplier": "A", "id": "One", "status": "approved"})
    key = execute(store, "sender", action="saveView", generation=1, spec=view)["id"]
    export = execute(store, "sender", action="exportView", generation=1, id=key)
    assert export["spec"] == view and len(export["rows"]) == 1
    for field in view["filters"]:
        changed = dict(view, filters={**view["filters"], field: "other"})
        with pytest.raises(Forbidden):
            execute(store, "sender", action="saveView", generation=1, spec=changed)



@pytest.mark.parametrize("source,field", [
    ("Queries", "response"), ("DS", "issued"), ("Supply / Deliveries", "received")
])
def test_dated_receipt_due_day_missing_and_late(source, field):
    from server.reports import dated_fields
    record = dict(source=source, due="2026-11-18", **{field: "2026-12-02"})
    assert dated_fields(record, "2026-11-18")["overdue"] == 0
    pending = dated_fields(record, "2026-11-30")
    assert pending["pendingLate"] == pending["overdue"] == 1
    assert pending["lateReceipt"] == 0 and pending[field] == ""
    received = dated_fields(record, "2026-12-02")
    assert received["lateReceipt"] == received["overdue"] == 1
    assert received["pendingLate"] == 0
    assert dated_fields(dict(record, **{field: ""}), "2026-11-30") == pending
    assert dated_fields(dict(record, **{field: record["due"]}), "2026-11-30")["overdue"] == 0


@pytest.mark.parametrize("source,factor", [("Delivery trend", 16), ("Delivery trend", 8),
                                           ("Obligation trend", 48), ("Inspection trend", 16)])
def test_cumulative_totals_are_for_last_visible_observation(source, factor):
    rows = [dict(fields=dict(asOf=date, source=source, planned=n * factor))
            for date, n in [("2026-11-30", 3), ("2026-09-30", 1), ("2026-10-31", 2)]]
    assert [g["totals"]["planned"] for g in summarize(rows, "asOf")] == [n * factor for n in (1, 2, 3)]
    assert summarize(rows, None, ["planned"])[0]["series"]["planned"]["value"] == factor * 3
    earlier = summarize(rows[1:], None)[0]
    assert earlier["totals"]["planned"] == factor * 2 and earlier["asOf"] == "2026-10-31"
    for row in rows:
        row["fields"]["source"] = "DS"
    assert summarize(rows, None)[0]["totals"]["planned"] == factor * 6


def test_backup_requires_matching_config_manifest_project_and_control():
    import hashlib
    import io
    import zipfile
    from server.backup_check import verify

    def archive(control, manifest=None):
        data = ("Project;Version;Date;Control" + chr(10) + "P;Build-B;2026-11-16;" + control).encode()
        expected = hashlib.sha256(data).hexdigest()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            z.writestr("Config.csv", data)
            z.writestr("SHA256SUMS.txt", (manifest or expected) + "  Config.csv")
        return buffer.getvalue(), expected

    raw, expected = archive("P-RESTORE-01")
    assert verify(raw, expected, "P")["outcome"] == "verified"
    assert verify(raw, expected, "Q")["outcome"] == "rejected"
    assert verify(raw, "0" * 64, "P")["outcome"] == "rejected"
    assert verify(*archive("P-RESTORE-01", "0" * 64), "P")["outcome"] == "rejected"
    assert verify(*archive("Q-RESTORE-01"), "P")["outcome"] == "rejected"


def test_pbs_opening_precedes_first_approval(tmp_path):
    store = Store(tmp_path / "project.sqlite3")
    cat = setup_catalog(store)
    cat["startup"] = True
    cat["records"][0]["fields"].update(source="PBS", module="M01", description="Module", sha256="a"*64)
    ids = assignments.stage(store, cat)
    authorize = dict(action="authorize", proposal=ids[0], reason="Checked")
    with pytest.raises(Forbidden):
        execute(store, "owner", **authorize)
    body = dict(action="createProject", pbs="a"*64, matrix=digest(sorted(ids)), generation=1,
                operator="admin", release="Two reviewers", exceptions="None")
    for user in ("sender", "admin", "client"):
        with pytest.raises(Forbidden):
            execute(store, user, **body)
    opened = execute(store, "owner", **body)
    assert execute(store, "owner", **body) == opened
    with pytest.raises(Forbidden):
        execute(store, "owner", **dict(body, exceptions="Changed"))
    assert execute(store, "owner", **authorize)["ok"]


def test_restore_rechecks_bytes_and_repeats_in_new_directory(tmp_path):
    import base64
    import hashlib
    import io
    import json
    import zipfile
    store = Store(tmp_path / "hub.sqlite3")
    for name, role in [("owner", "R05"), ("admin", "R17"), ("tester", "R17")]:
        store.add_user(name, role, token_urlsafe(20))
    content = b"project;version;date;control" + bytes([10]) + b"North;A;2026-11-30;North-RESTORE-01"
    expected = hashlib.sha256(content).hexdigest()
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("Config.csv", content)
        z.writestr("SHA256SUMS.txt", expected + "  Config.csv")
    archive = raw.getvalue()
    event = dict(archive="A.zip", archiveSha256=hashlib.sha256(archive).hexdigest(),
                 stand="TEST-North", approval="INC-1", expected=expected)
    scope = dict(dashboard("Archive")["scope"], object_type="service", status="active")
    record = dict(scope=scope, fields={"event": "Restore " + json.dumps(event)})
    grant = dict(scope=scope, fields=["event"], actions=["diagnose"])
    approve(store, dict(project="North", authorities=["owner", "admin"], records=[record],
                        proposals=[dict(account="tester", role="R17", grants=[grant])]))
    body = dict(action="backupTest", generation=1, ref=digest(scope), name="A.zip",
                content=base64.b64encode(archive).decode())
    first = execute(store, "tester", **body)
    assert first == execute(store, "tester", **body)
    (tmp_path / first["file"]).rename(tmp_path / "absent.csv")
    second = execute(store, "tester", **body)
    assert second["previous"] == first["id"] and second["file"] != first["file"]
    (tmp_path / second["file"]).write_bytes(b"incomplete")
    third = execute(store, "tester", **body)
    assert third["previous"] == second["id"] and (tmp_path / third["file"]).read_bytes() == content
    assert (tmp_path / second["file"]).read_bytes() == b"incomplete"
    log = execute(store, "tester", action="backupHistory", ref=body["ref"], generation=1)
    assert [r["outcome"] for r in log["tests"]] == ["unavailable", "unavailable", "restored"]



def test_open_risk_can_have_a_measure_without_closing_the_issue():
    from server.training_rules import risk_status, reply_text
    row = dict(openCount=1, resource="Time", decision="R08", decisionDate="2026-11-15")
    assert risk_status(row, "2026-11-14") == dict(needsDecision=1, actionSet=0)
    assert risk_status(row, "2026-11-15") == dict(needsDecision=0, actionSet=1)
    assert risk_status(dict(row, openCount=0), "2026-11-30") == dict(needsDecision=0, actionSet=0)
    assert reply_text({"Событие": "Ответ"}) == {"responseText": ""}
    assert reply_text({"Событие": "Ответ", "Текст ответа": "Page 2"}) == {"responseText": "Page 2"}



def test_breakdown_and_grand_total_cover_the_same_periods():
    from server.reports import summarize_view
    rows = [dict(fields=dict(source="DS quality", asOf=d, supplier=s, links=n, unproven=u))
            for d, s, n, u in [("2026-09-30", "A", 115, 0), ("2026-09-30", "B", 112, 0),
                               ("2026-10-31", "A", 115, 0), ("2026-10-31", "B", 115, 1),
                               ("2026-11-30", "A", 115, 0), ("2026-11-30", "B", 115, 0)]]
    spec = dict(group="supplier", measures=["unprovenRate"])
    view = summarize_view(rows, spec)
    assert view["overall"]["interval"] == ["2026-09-30", "2026-11-30"]
    assert view["overall"]["series"]["unprovenRate"]["value"] == 1 / 687
    assert [g["totals"]["links"] for g in view["groups"]] == [345, 342]
    recent = summarize_view(rows, spec, "2026-11-30")
    assert recent["overall"]["totals"] == {"links": 230, "unproven": 0}
    assert len(recent["rows"]) == 2
    with pytest.raises(Forbidden):
        summarize_view(rows, spec, "2026-12-31")
    assert summarize_view(rows, dict(spec, group="asOf"))["overall"] == recent["overall"]


def test_build_change_uses_separate_prechange_snapshot(tmp_path):
    import json
    from server.training_builds import STEPS
    path = tmp_path / "hub.sqlite3"
    store = Store(path)
    cat = setup_catalog(store)
    store.add_user("observer", "R17", token_urlsafe(20))
    grants = []
    for build, state in [("Build-A", "Success"), ("Build-B", "Failure")]:
        label = dict(dashboard(build)["scope"], object_type="service", status="active")
        event = dict(service="Hub", exchange="North-" + build, date="2026-11-30",
                     version=build, sync=state, downtime=2, milliseconds=75)
        cat["records"].append(dict(scope=label, fields=dict(event="Health " + json.dumps(event))))
        grants.append(dict(scope=label, actions=["diagnose"], fields=["event"]))
    cat["proposals"].append(dict(role="R17", account="observer", grants=grants))
    proposals = approve(store, cat)
    cmd = dict(action="buildHistory", generation=1)
    with pytest.raises(Forbidden):
        execute(store, "sender", **cmd)
    original = execute(store, "observer", **cmd)
    for step, expected in zip(STEPS, ["Build-A", "Build-B", "Build-B", "Build-A"]):
        state = execute(store, "observer", **cmd)
        assert state["next"] == step
        change = dict(action=step, generation=1, parent=state["events"][-1]["id"] if state["events"] else state["source"],
                      reason="Exercise", source=state["source"])
        if step == "recordFailure":
            with pytest.raises(Forbidden):
                execute(store, "observer", **change, exchange="North-Build-A")
            change["exchange"] = "North-Build-B"
        event = execute(store, "observer", **change)
        assert event == execute(store, "observer", **change)
        assert event["snapshotHash"] == original["verified"] and event["build"] == expected
        store = Store(path)
        assert execute(store, "observer", **cmd)["verified"] == event["verified"]
    final = execute(store, "observer", **cmd)
    assert final["config"] == original["config"] and len(final["events"]) == 4
    execute(store, "owner", action="revoke", proposal=proposals[-1], reason="Expired")
    with pytest.raises(Forbidden):
        execute(store, "observer", **dict(cmd, generation=2))


def test_check_recipients_never_publishes_or_authorizes_forwarding(active):
    store, _, _ = active
    before = execute(store, "client", generation=1, action="views")
    key = execute(store, "sender", generation=1, action="saveView", spec=spec())["id"]
    action = dict(action="checkShare", generation=1, id=key)
    assert execute(store, "sender", **action, recipients=["client"])["id"] == key
    for names in (["*"], ["client","admin"], ["client","client"], []):
        with pytest.raises(Forbidden):
            execute(store, "sender", **action, recipients=names)
    with pytest.raises(Forbidden):
        execute(store, "client", **action, recipients=["sender"])
    assert before == execute(store, "client", generation=1, action="views")


def test_pbs_named_operator_and_independent_application(tmp_path):
    store = Store(tmp_path / "separate.sqlite3")
    cat = setup_catalog(store)
    store.add_user("backup", "R17", token_urlsafe(20))
    cat["authorities"].append("backup")
    cat["startup"] = True
    cat["records"][0]["fields"].update(source="PBS", module="M01", description="Module", sha256="a"*64)
    scope = dict(dashboard("Health")["scope"], object_type="service", status="active")
    cat["records"].append(dict(scope=scope, fields={"event": "Diagnostic"}))
    cat["proposals"].append(dict(account="admin", role="R17", grants=[
        dict(scope=scope, fields=["event"], actions=["diagnose"])]))
    ids = assignments.stage(store, cat)
    opening = execute(store, "owner", action="createProject", pbs="a"*64, matrix=digest(sorted(ids)),
                      generation=1, operator="admin", release="Internal rules", exceptions="None")

    def menu(who):
        with store.connect() as db:
            return assignments.command(db, assignments.identity(db, who), dict(action="menu"))

    def manage(who, op, key):
        return execute(store, who, action=op, proposal=key, reason="Private approval note")

    for key in ids:
        manage("owner", "authorize", key)
    assert menu("admin")["technical"][0]["opening"] == opening["id"]
    assert "opening" not in menu("backup")["technical"][0]
    assert [p["id"] for p in menu("backup")["queue"]] == [ids[2]]
    assert [p["id"] for p in menu("admin")["queue"]] == ids[:2]
    for user, proposal in [("backup", ids[1]), ("admin", ids[2]), ("owner", ids[1])]:
        with pytest.raises(Forbidden):
            manage(user, "apply", proposal)
    assert len(menu("admin")["technical"][0]["events"]) == 3
    manage("backup", "apply", ids[2])
    manage("admin", "apply", ids[1])
    with pytest.raises(Forbidden):
        manage("admin", "apply", ids[1])
    manage("owner", "revoke", ids[1])
    new = manage("owner", "restore", ids[1])["proposal"]
    assert new != ids[1]
    with pytest.raises(Forbidden):
        manage("backup", "apply", new)
    manage("admin", "apply", new)
    reopened = Store(tmp_path / "separate.sqlite3")
    with reopened.connect() as db:
        admin = assignments.command(db, assignments.identity(db, "admin"), dict(action="menu"))
    event = admin["technical"][0]["events"][0]
    assert event["request"] == new[:12] and event["action"] == "apply"
    assert set(event) == {"request", "action", "at"}
    for private in ("Private approval note", "Internal rules", "client", "supplier", "sender"):
        assert private not in str(admin)
