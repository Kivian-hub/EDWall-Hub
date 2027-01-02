"""Training dispatch journal for named EPC extracts. Neither issue nor receipt is an engineering approval."""

import json
from .assignment_inventory import check_grant, digest, encode, require, stamp
from .assignments import allowed, grants, identity

SCHEMA = """
CREATE TABLE IF NOT EXISTS dispatch_scope (
    project TEXT, person TEXT, staff TEXT, role TEXT, ref TEXT,
    PRIMARY KEY(project,person), UNIQUE(project,staff));
CREATE TABLE IF NOT EXISTS dispatch_note (
    project TEXT, code TEXT, sender TEXT, recipient TEXT, content TEXT, checksum TEXT,
    PRIMARY KEY(project,code));
CREATE TABLE IF NOT EXISTS dispatch_history (
    project TEXT, code TEXT, kind TEXT, data TEXT, PRIMARY KEY(project,code,kind));
"""

DEPENDENCIES = {
    "07.12": ("07.11", "08.06"),
    "08.07": ("07.12",),
    "08.10": ("09.12",),
    # Each transfer within the change request needs the previous recipient's
    # acknowledgement. The preceding site supervision record stays in Audit.
    "09.05": ("09.04",),
    "09.06": ("09.05",),
    "09.07": ("09.06",),
    "09.08": ("09.07",),
    "09.09": ("09.08",),
}


def prepare(store, project, desk):
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for staff, (name, ref, entries) in desk.items():
            person, _, role = identity(db, name)
            require(name == project + "-" + staff and role == staff[:3])
            db.execute(
                "INSERT INTO dispatch_scope VALUES(?,?,?,?,?)",
                (project, person, staff, role, ref),
            )
            for entry in entries:
                if entry["sender"] != staff:
                    continue
                recipient = entry["recipient"]
                code = entry["code"]
                require(
                    recipient in desk
                    and recipient != staff
                    and entry["project"] == project
                )
                require(entry["id"] == project + "-EPC-" + code.replace(".", ""))
                db.execute(
                    "INSERT INTO dispatch_note VALUES(?,?,?,?,?,?)",
                    (project, code, staff, recipient, encode(entry), digest(entry)),
                )


def check_assignment(db, ref, role, primary, fields, actions, proposal):
    """Constrain correspondence to the named desk, distinct from reading or exporting project data."""
    row = db.execute(
        """SELECT d.project,d.staff,r.content_hash,r.label
           FROM dispatch_scope d JOIN principals p ON d.person=p.person
           JOIN resources r ON r.ref=d.ref AND r.project=d.project
           WHERE d.ref=? AND d.role=? AND p.name=?""",
        (ref, role, proposal["account"]),
    ).fetchone()
    require(
        row
        and primary == role
        and not proposal.get("create")
        and not proposal.get("reports")
    )
    project, staff, checksum, label = row
    require(proposal["account"] == project + "-" + staff)
    scope = json.loads(label)
    expected = project + "-Desk-" + staff
    require(scope["object_id"] == expected and scope["organization"] == role)
    technical = role == "R17"
    attrs = (
        dict(event="EPC dispatch")
        if technical
        else dict(id=expected, status=scope["status"], desk="EPC dispatch")
    )
    require(checksum == digest(attrs) and fields == attrs.keys())
    base = "diagnose" if technical else "card"
    require(actions == {base, "exchangeExtract"})
    check_grant(role, scope, {base}, fields)


def authorize(db, profile, project):
    person, generation, role = profile
    row = db.execute(
        "SELECT staff,ref FROM dispatch_scope WHERE project=? AND person=? AND role=?",
        (project, person, role),
    ).fetchone()
    allowed(row)
    grants(
        db, person, generation, project, "diagnose" if role == "R17" else "card", row[1]
    )
    grants(db, person, generation, project, "exchangeExtract", row[1])
    return row[0]


def prior(db, project, code, kind):
    old = db.execute(
        "SELECT data FROM dispatch_history WHERE project=? AND code=? AND kind=?",
        (project, code, kind),
    ).fetchone()
    return json.loads(old[0]) if old else None


def records(db, project, staff):
    for code, sender, recipient, content, checksum in db.execute(
        "SELECT code,sender,recipient,content,checksum FROM dispatch_note "
        "WHERE project=? AND (sender=? OR recipient=?) ORDER BY code",
        (project, staff, staff),
    ):
        issued = prior(db, project, code, "issue")
        if not issued and recipient == staff:
            continue
        record = json.loads(content)
        allowed(digest(record) == checksum)
        yield dict(
            # A sender must see that a prerequisite is missing without learning
            # the identity or contents of another desk's correspondence.
            waiting=not issued and any(
                not prior(db, project, item, "receive")
                for item in DEPENDENCIES.get(code, ())
            ),
            record=record,
            sha256=checksum,
            issued=issued,
            received=prior(db, project, code, "receive"),
        )


def command(db, profile, body):
    project = body["project"]
    staff = authorize(db, profile, project)
    keys = {"action", "generation", "project"}
    if body["action"] == "dispatchDesk":
        allowed(body.keys() == keys)
        return dict(staff=staff, rows=list(records(db, project, staff)))
    allowed(body.keys() == keys | {"code", "sha256", "parent"})
    code = body["code"]
    row = next(
        (r for r in records(db, project, staff) if r["record"]["code"] == code), None
    )
    allowed(row and body["sha256"] == row["sha256"] and not row["received"])
    doc = row["record"]
    if body["action"] == "dispatchIssue":
        allowed(doc["sender"] == staff and not row["issued"] and body["parent"] is None)
        receiver = identity(db, project + "-" + doc["recipient"])
        allowed(authorize(db, receiver, project) == doc["recipient"])
        if row["waiting"]:
            return dict(waiting=True)
        kind = "issue"
    else:
        allowed(
            body["action"] == "dispatchReceive"
            and doc["recipient"] == staff
            and row["issued"]
            and row["issued"]["id"] == body["parent"]
        )
        kind = "receive"
    data = dict(
        project=project,
        code=code,
        kind=kind,
        actor=staff,
        at=stamp(),
        parent=body["parent"],
        sha256=row["sha256"],
        generation=profile[1],
        training=True,
    )
    data["id"] = digest(data)
    db.execute(
        "INSERT INTO dispatch_history VALUES(?,?,?,?)",
        (project, code, kind, encode(data)),
    )
    return data
