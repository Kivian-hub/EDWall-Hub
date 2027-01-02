"""Isolated grant and journal checks. No training workspace is opened."""

from secrets import token_urlsafe
import pytest
from server import assignments, dispatch
from server.assignment_inventory import digest
from server.store import Store, Forbidden


def act(store, account, action, **extra):
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if action not in {"authorize", "apply", "revoke"}:
            extra.setdefault("generation", 1)
        body = dict(project="North", action=action)
        body.update(extra)
        return assignments.command(
            db,
            assignments.identity(db, account),
            body,
        )


@pytest.fixture
def roster(tmp_path, request):
    store = Store(tmp_path / "dispatch.sqlite3")
    catalog = dict(
        project="North", authorities=["owner", "admin"], records=[], proposals=[]
    )
    for name, role in [
        ("owner", "R05"),
        ("admin", "R17"),
        ("North-R05", "R05"),
        ("North-R08", "R08"),
    ]:
        store.add_user(name, role, token_urlsafe(25))
    notes = [
        dict(
            id="North-EPC-" + code.replace(".", ""),
            code=code,
            sender="R05",
            recipient="R08",
            project="North",
        )
        for code in getattr(request, "param", ("01.01", "07.12"))
    ]
    desk = {}
    for role in ("R05", "R08"):
        scope = dict(
            project="North",
            organization=role,
            contract="First",
            discipline="ME",
            module="M01",
            package="Order",
            revision="01",
            status="approved",
            object_type="publication" if role == "R05" else "dashboard",
            object_id="North-Desk-" + role,
        )
        name = "North-" + role
        desk[role] = (name, digest(scope), notes)
        catalog["records"].append(
            dict(
                scope=scope,
                fields=dict(
                    id=scope["object_id"], status="approved", desk="EPC dispatch"
                ),
            )
        )
        grant = dict(
            scope=scope,
            actions=["card", "exchangeExtract"],
            fields=["id", "status", "desk"],
        )
        catalog["proposals"].append(dict(account=name, role=role, grants=[grant]))
    dispatch.prepare(store, "North", desk)
    import copy

    for target in ["other", "export", "status"]:
        bad = copy.deepcopy(catalog)
        if target == "other":
            bad["proposals"][0]["account"] = "owner"
        elif target == "export":
            bad["proposals"][0]["grants"][0]["actions"].append("export")
        else:
            bad["proposals"][0]["grants"][0]["fields"].remove("status")
        with pytest.raises(ValueError):
            assignments.stage(store, bad)
    keys = assignments.stage(store, catalog)
    for key in keys:
        for account, op in [("owner", "authorize"), ("admin", "apply")]:
            act(store, account, op, proposal=key, reason="Reviewed")
    return store, keys


def test_hidden_until_addressed_and_parent_checked(roster):
    store, _ = roster
    assert not act(store, "North-R08", "dispatchDesk")["rows"]
    for user, opts in [
        ("North-R05", dict(project="South")),
        ("owner", {}),
        ("North-R08", dict(generation=0)),
    ]:
        with pytest.raises(Forbidden):
            act(store, user, "dispatchDesk", **opts)
    first, blocked = act(store, "North-R05", "dispatchDesk")["rows"]
    assert first["waiting"] is False
    assert blocked["waiting"] is True
    assert "07.11" not in str(blocked) and "08.06" not in str(blocked)
    assert act(
        store,
        "North-R05",
        "dispatchIssue",
        code="07.12",
        parent=None,
        sha256=blocked["sha256"],
    ) == {"waiting": True}
    args = dict(code="01.01", parent=None, sha256=first["sha256"])
    with pytest.raises(Forbidden):
        act(store, "North-R05", "dispatchIssue", **dict(args, sha256=blocked["sha256"]))
    sent = act(store, "North-R05", "dispatchIssue", **args)
    with pytest.raises(Forbidden):
        act(store, "North-R08", "dispatchReceive", **args)
    args["parent"] = sent["id"]
    with pytest.raises(Forbidden):
        act(store, "North-R05", "dispatchReceive", **args)
    receipt = act(store, "North-R08", "dispatchReceive", **args)
    assert receipt["parent"] == sent["id"]
    with pytest.raises(Forbidden):
        act(store, "North-R08", "dispatchReceive", **args)


def test_recipient_must_remain_authorized(roster):
    store, keys = roster
    first = act(store, "North-R05", "dispatchDesk")["rows"][0]
    act(store, "owner", "revoke", proposal=keys[1], reason="Training finished")
    with pytest.raises(Forbidden):
        act(
            store,
            "North-R05",
            "dispatchIssue",
            code="01.01",
            parent=None,
            sha256=first["sha256"],
        )
    with pytest.raises(Forbidden):
        act(store, "North-R08", "dispatchDesk")


@pytest.mark.parametrize(
    "roster",
    [tuple(f"09.{k:02}" for k in range(4, n + 1)) for n in range(5, 10)],
    indirect=True,
)
def test_change_request_needs_the_previous_receipt(roster):
    store, _ = roster

    def current():
        return act(store, "North-R05", "dispatchDesk")["rows"]

    def send(row):
        return act(store, "North-R05", "dispatchIssue", code=row["record"]["code"],
                   parent=None, sha256=row["sha256"])

    *earlier, previous, following = current()
    assert send(following) == {"waiting": True}
    assert current()[-1]["waiting"]

    def acknowledge(row, issued):
        return act(store, "North-R08", "dispatchReceive", code=row["record"]["code"],
                   parent=issued["id"], sha256=row["sha256"])

    for row in earlier:
        acknowledge(row, send(row))
    issued = send(previous)
    assert send(following) == {"waiting": True}
    assert current()[-1]["waiting"]
    acknowledge(previous, issued)
    assert current()[-1]["waiting"] is False
    assert send(following)["id"]
