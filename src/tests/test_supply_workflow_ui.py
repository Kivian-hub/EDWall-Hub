"""Unit tests for Hub Supply workflow (R10 reply, R09 return/accept, S08 module availability)."""
import pathlib
import sys
from secrets import token_urlsafe
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from server import assignments, store
from server.assignment_inventory import resource
from server.store import Forbidden


def _exec(st, account, project="PRJ", **body):
    with st.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        return assignments.command(db, assignments.identity(db, account), dict(project=project, **body))


def _gen(st, account):
    with st.connect() as db:
        return assignments.command(db, assignments.identity(db, account), dict(action="menu"))["generation"]


def _setup(tmp_path):
    st = store.Store(tmp_path / "hub.db")
    assignments.initialize(st)
    for name, role in [
        ("P-R05", "R05"), ("P-R09", "R09"), ("P-R10-V01", "R10"),
        ("P-R10-V02", "R10"), ("P-R16", "R16"), ("P-R17", "R17"),
        ("OTHER-R05", "R05"),
    ]:
        st.add_user(name, role, token_urlsafe(18))

    scope_v1 = dict(project="PRJ", organization="V01", contract="C1", discipline="ME",
                    module="M01", package="P1", revision="01", status="open",
                    object_type="supply", object_id="PRJ-S001")
    fields_v1 = dict(id="PRJ-S001", line="PRJ-S001", sourceId="PRJ-T001", source="Supply / Deliveries",
                     supplier="V01", status="open", due="2026-11-15", received="2026-11-10",
                     reviewed="", accepted="", notice="yes")
    ref_v1 = resource(scope_v1, fields_v1)

    scope_v1_v = dict(scope_v1, object_type="passport", object_id="PRJ-S001-V01")
    fields_v1_v = dict(fields_v1, id="PRJ-S001-V01", originRef=ref_v1)

    scope_v2 = dict(scope_v1, organization="V02", object_id="PRJ-S002")
    fields_v2 = dict(fields_v1, id="PRJ-S002", line="PRJ-S002", sourceId="PRJ-T002", supplier="V02")
    ref_v2 = resource(scope_v2, fields_v2)

    scope_v2_v = dict(scope_v2, object_type="passport", object_id="PRJ-S002-V02")
    fields_v2_v = dict(fields_v2, id="PRJ-S002-V02", originRef=ref_v2)

    scope_ob = dict(scope_v1, object_type="obligation", object_id="PRJ-S001-PS")
    fields_ob = dict(fields_v1, id="PRJ-S001-PS", source="Supply / Obligations", fulfilled="", code="PS")

    all_f = ["id", "line", "sourceId", "source", "supplier", "status", "due", "received", "reviewed", "accepted", "notice"]
    ven_f = all_f + ["originRef"]
    ob_f = all_f + ["fulfilled", "code"]
    catalog = dict(
        project="PRJ",
        authorities=["P-R05", "P-R17"],
        records=[
            dict(scope=scope_v1, fields=fields_v1),
            dict(scope=scope_v1_v, fields=fields_v1_v),
            dict(scope=scope_v2, fields=fields_v2),
            dict(scope=scope_v2_v, fields=fields_v2_v),
            dict(scope=scope_ob, fields=fields_ob),
        ],
        proposals=[
            dict(account="P-R09", role="R09", grants=[
                dict(scope=scope_v1, actions=["card", "request", "track"], fields=all_f),
                dict(scope=scope_v2, actions=["card", "request", "track"], fields=all_f),
            ]),
            dict(account="P-R10-V01", role="R10", grants=[
                dict(scope=scope_v1_v, actions=["card", "reply"], fields=ven_f),
            ]),
            dict(account="P-R10-V02", role="R10", grants=[
                dict(scope=scope_v2_v, actions=["card", "reply"], fields=ven_f),
            ]),
            dict(account="P-R16", role="R16", grants=[
                dict(scope=scope_ob, actions=["card", "notify", "track"], fields=ob_f),
            ]),
        ],
    )
    for pid in assignments.stage(st, catalog):
        _exec(st, "P-R05", action="authorize", proposal=pid, reason="approved")
        _exec(st, "P-R17", action="apply", proposal=pid, reason="applied")
    return st, ref_v1, ref_v2


def test_no_typeahead_without_suggestion_permission(tmp_path):
    st, _, _ = _setup(tmp_path)
    gen = _gen(st, "P-R09")
    assert _exec(st, "P-R09", generation=gen, action="resources")["canSuggest"] is False
    with pytest.raises(Forbidden):
        _exec(st, "P-R09", generation=gen, action="suggest", query="PRJ")


def test_supply_reply_review_and_vendor_isolation(tmp_path):
    st, ref_v1, _ = _setup(tmp_path)
    g09 = _gen(st, "P-R09")
    req = _exec(st, "P-R09", generation=g09, action="request",
                ref=ref_v1, to="P-R10-V01", due="2026-11-20", note="Need Passport R00")
    mid = req["id"]

    # V02 cannot see or reply to V01's request
    g_v2 = _gen(st, "P-R10-V02")
    assert _exec(st, "P-R10-V02", generation=g_v2, action="supplyThread")["messages"] == []
    with pytest.raises(Forbidden):
        _exec(st, "P-R10-V02", generation=g_v2, action="supplyReply",
              messageId=mid, revision="00", evidence="Passport_R00.pdf", note="Forged", content=_document("00"))

    # V01 sees request and sends rev 00 -> R09 returns -> V01 sends rev 01 -> R09 accepts
    g_v1 = _gen(st, "P-R10-V01")
    msgs = _exec(st, "P-R10-V01", generation=g_v1, action="supplyThread")["messages"]
    assert len(msgs) == 1 and msgs[0]["id"] == mid
    assert msgs[0]["fromParticipant"] == {"role": "R09", "vendor": ""}
    assert msgs[0]["toParticipant"] == {"role": "R10", "vendor": "V01"}
    r00 = _exec(st, "P-R10-V01", generation=g_v1, action="supplyReply",
                messageId=mid, revision="00", evidence="Passport_R00.pdf", note="Serial SN-OLD", content=_document("00"))
    # R10 cannot review own reply
    with pytest.raises(Forbidden):
        _exec(st, "P-R10-V01", generation=g_v1, action="supplyReview",
              replyId=r00["id"], decision="accepted", reason="Self")

    rev_ret = _exec(st, "P-R09", generation=g09, action="supplyReview",
                    replyId=r00["id"], decision="returned", reason="Mismatch serial")
    assert rev_ret["decision"] == "returned"
    r01 = _exec(st, "P-R10-V01", generation=g_v1, action="supplyReply",
                messageId=mid, revision="01", evidence="Passport_R01.pdf", note="Fixed serial", content=_document("01"))
    rev_acc = _exec(st, "P-R09", generation=g09, action="supplyReview",
                    replyId=r01["id"], decision="accepted", reason="Verified")
    assert rev_acc["decision"] == "accepted"
    thread = _exec(st, "P-R09", generation=g09, action="supplyThread")["messages"]
    assert [r["decision"] for r in thread[0]["replies"]] == ["returned", "accepted"]
    for reply in thread[0]["replies"]:
        assert reply["repliedBy"] == msgs[0]["toParticipant"]
        assert reply["reviewedBy"] == msgs[0]["fromParticipant"]
    for day, counts in [("2000-01-01", (0, 0, 0)), (rev_acc["at"][:10], (2, 1, 1))]:
        summary = _exec(st, "P-R09", generation=g09, action="supply", date=day)
        assert summary["passports"] == dict(zip(("received", "returned", "accepted"), counts))
        assert summary["accepted"] == 0  # the source register remains immutable


def test_s08_module_availability_dual_control(tmp_path):
    st, _, _ = _setup(tmp_path)
    g05 = _gen(st, "P-R05")
    g17 = _gen(st, "P-R17")
    g09 = _gen(st, "P-R09")

    # R09 and foreign project R05 cannot change module availability
    with pytest.raises(Forbidden):
        _exec(st, "P-R09", generation=g09, action="moduleAvailability",
              op="request", enabled=False, reason="Bypass")
    with pytest.raises(Forbidden):
        _exec(st, "OTHER-R05", generation=0, action="moduleAvailability",
              op="request", enabled=False, reason="Cross project")

    # R05 requests pause; still enabled until R17 applies
    req = _exec(st, "P-R05", generation=g05, action="moduleAvailability",
                op="request", enabled=False, reason="Maintenance S08")
    assert req["enabled"] is True and req["state"] == "pending"

    # R05 cannot self-apply
    with pytest.raises(Forbidden):
        _exec(st, "P-R05", generation=g05, action="moduleAvailability",
              op="apply", id=req["id"], reason="Self apply")

    # R17 applies -> supply endpoints return Forbidden, while resources still work
    applied = _exec(st, "P-R17", generation=g17, action="moduleAvailability",
                    op="apply", id=req["id"], reason="Applied per R05")
    assert applied["enabled"] is False
    with pytest.raises(Forbidden):
        _exec(st, "P-R09", generation=g09, action="supply", date="2026-11-30")
    with pytest.raises(Forbidden):
        _exec(st, "P-R09", generation=g09, action="supplyThread")
    res = _exec(st, "P-R09", generation=g09, action="resources")
    assert len(res["rows"]) == 2

    # R05 requests resume -> R17 applies -> supply works again!
    req2 = _exec(st, "P-R05", generation=g05, action="moduleAvailability",
                 op="request", enabled=True, reason="Resume S08")
    applied2 = _exec(st, "P-R17", generation=g17, action="moduleAvailability",
                     op="apply", id=req2["id"], reason="Restored")
    assert applied2["enabled"] is True
    totals = _exec(st, "P-R09", generation=g09, action="supply", date="2026-11-30")
    assert totals["deliveries"] == 2

def _document(revision):
    import base64
    return base64.b64encode(b"%PDF-1.7\n% Sheet " + revision.encode() + b"\n%%EOF\n").decode()


def _request(st, ref):
    return _exec(st, "P-R09", action="request", ref=ref, generation=_gen(st, "P-R09"),
                 to="P-R10-V01", due="2026-11-20", note="Submit passport")["id"]


def _answer(st, mid, revision="00", **changes):
    params = dict(generation=_gen(st, "P-R10-V01"), action="supplyReply", revision=revision,
                  evidence="Passport.pdf", note="Attached", messageId=mid, content=_document(revision))
    return _exec(st, "P-R10-V01", **dict(params, **changes))


def test_missing_attachment_cannot_be_a_passport(tmp_path):
    st, ref, _ = _setup(tmp_path)
    mid = _request(st, ref)
    with pytest.raises(Forbidden):
        _exec(st, "P-R10-V01", generation=_gen(st, "P-R10-V01"), action="supplyReply",
              messageId=mid, revision="00", evidence="Passport.pdf", note="Name only")
    for wrong in ("", "not base64", "YWJj", 1, "JVBERi0xLjcK"):
        with pytest.raises(Forbidden):
            _answer(st, mid, content=wrong)
    with pytest.raises(Forbidden):
        _answer(st, mid, evidence="../fake.pdf")


def test_file_is_bound_to_reply_and_authorized_thread(tmp_path):
    import base64
    import hashlib
    st, ref, _ = _setup(tmp_path)
    mid = _request(st, ref)
    original = base64.b64decode(_document("00"))
    reply = _answer(st, mid)
    for user in ("P-R10-V01", "P-R09"):
        g = _gen(st, user)
        msg = _exec(st, user, generation=g, action="supplyThread")["messages"][0]
        meta = msg["replies"][0]
        assert meta["sha256"] == hashlib.sha256(original).hexdigest()
        assert meta["size"] == len(original) and "content" not in meta
        assert _exec(st, user, generation=g, action="supplyFile", replyId=reply["id"]) == original
    for user in ("P-R10-V02", "P-R16", "P-R17"):
        with pytest.raises(Forbidden):
            _exec(st, user, generation=_gen(st, user), action="supplyFile", replyId=reply["id"])


def test_one_open_revision_and_no_duplicates_after_return_or_accept(tmp_path):
    from server.store import Conflict
    st, ref, _ = _setup(tmp_path)
    mid = _request(st, ref)
    first = _answer(st, mid)
    with pytest.raises(Conflict):
        _answer(st, mid, "01")
    _exec(st, "P-R09", generation=_gen(st, "P-R09"), action="supplyReview",
          replyId=first["id"], decision="returned", reason="Fix serial")
    for revision, data in (("00", "changed"), ("01", "00")):
        with pytest.raises(Conflict):
            _answer(st, mid, revision, content=_document(data))
    last = _answer(st, mid, "01")
    _exec(st, "P-R09", generation=_gen(st, "P-R09"), action="supplyReview",
          replyId=last["id"], decision="accepted", reason="Serial verified")
    for revision in ("01", "02"):
        with pytest.raises(Conflict):
            _answer(st, mid, revision)
    msg = _exec(st, "P-R09", generation=_gen(st, "P-R09"), action="supplyThread")["messages"][0]
    assert [r["decision"] for r in msg["replies"]] == ["returned", "accepted"]


def test_pending_request_is_superseded_and_cannot_undo_later_decision(tmp_path):
    from server.store import Conflict
    st, _, _ = _setup(tmp_path)

    def request(state):
        return _exec(st, "P-R05", generation=_gen(st, "P-R05"), action="moduleAvailability",
                     op="request", enabled=state, reason="Maintenance")

    def apply(item):
        return _exec(st, "P-R17", generation=_gen(st, "P-R17"), action="moduleAvailability",
                     op="apply", id=item["id"], reason="Verified")

    old = request(False)
    current = request(False)
    assert current["events"][0]["state"] == "superseded"
    with pytest.raises(Conflict):
        apply(old)
    assert apply(current)["enabled"] is False
    assert apply(request(True))["enabled"] is True
    with pytest.raises(Conflict):
        apply(old)
    state = _exec(st, "P-R05", generation=_gen(st, "P-R05"), action="moduleAvailability", op="status")
    assert state["enabled"] and [r["state"] for r in state["events"]] == ["superseded", "applied", "applied"]

def test_browser_offers_actual_file_and_reports_contract_pause():
    src = pathlib.Path(__file__).resolve().parents[1] / "server"
    messages = (src / "supply_ui.js").read_text(encoding="utf-8")
    transport = (src / "assigned.js").read_text(encoding="utf-8")
    assert 'type = "file"' in messages and 'ask("supplyFile"' in messages
    assert "SHA-256" in messages and "arrayBuffer()" in messages
    assert "MODULE_DISABLED" in transport and "X-Hub-Upload" in transport


def test_find_and_export_keep_their_row_when_results_are_cleared():
    src = pathlib.Path(__file__).resolve().parents[1] / "server"
    page = (src / "assigned.html").read_text(encoding="utf-8")
    assert "html {scrollbar-gutter:stable}" in page
