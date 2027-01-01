"""Local EPC references. The signed originals and engineering decisions remain upstream."""
import hashlib
import json
import re

from .assignment_inventory import digest, require, stamp
from .assignments import allowed, grants, identifier, identity, project_rows
from .assignment_inventory import exact


# Each event indexes a reviewed source. No amounts, measurements or status edits from the client.
STEPS = {
    "DEV-04": (
        ("R09", "requestReview", "04.05", "open"),
        ("R10", "registerReply", "04.06", "answered"),
        ("R06", "confirmReview", "04.07", "confirmed"),
        ("R09", "linkOrder", "04.10", "linked"),
    ),
    "NCR-07": (
        ("R18", "recordShortage", "07.07", "blocked"),
        ("R09", "registerClaim", "07.09", "claimed"),
        ("R10", "linkSupplement", "07.10", "awaitingControl"),
        ("R09", "linkInspection", "07.11", "inspected"),
        ("R18", "recordIssue", "07.12", "issued"),
        ("R12", "linkInstallation", "08.07", "installed"),
    ),
}

ROUTES = {"OP-17": ("R23", "09.09"), "SITE-02": ("R12", "08.02")}
AUDIENCES = {
    "OP-17": {"R23", "R19"},
    "SITE-02": {"R12", "R19"},
    "DEV-04": {"R06", "R09", "R10", "R16"},
    "NCR-07": {"R09", "R10", "R12", "R18", "R20"},
    "WORK-02": {"R12", "R19", "R23"},
    "COMMISSION": {"R24"},
    "RISK-3D": {"R05", "R08"},
    "H001": {"R05", "R08"},
}
DOCUMENTS = {
    "OP-17": {"R23": "0909", "R19": "0909"},
    "SITE-02": {"R12": "0802", "R19": "0802"},
    "DEV-04": {"R06": "0406", "R09": "0407", "R10": "0405", "R16": "0410"},
    "NCR-07": {"R09": "0708", "R10": "0709", "R12": "0807", "R18": "0705", "R20": "0711"},
    "WORK-02": {"R12": "0801", "R19": "0611", "R23": "0612"},
    "COMMISSION": {"R24": "1211"},
    "H001": {"R05": "1107", "R08": "1107"},
}
DIRECT = {"R18", "R19", "R20", "R23", "R24"}
READ = {"card", "link", "search", "filter"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS epc_files(
    ref TEXT PRIMARY KEY,sha TEXT NOT NULL,content BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS epc_events(
    item TEXT, step INTEGER, actor TEXT, event TEXT NOT NULL, PRIMARY KEY(item,step));
CREATE TABLE IF NOT EXISTS epc_followups(
    item TEXT, manager TEXT, epoch INTEGER, assignee TEXT, version INTEGER, event TEXT,
    PRIMARY KEY(item,manager,epoch));
CREATE TABLE IF NOT EXISTS epc_gates(ref TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS epc_notices(
    ref TEXT, recipient TEXT, generation INTEGER, sender TEXT, issued TEXT NOT NULL,
    acknowledged TEXT, PRIMARY KEY(ref,recipient,generation));
CREATE TABLE IF NOT EXISTS epc_delivery(
    person TEXT, generation INTEGER, ref TEXT, sha TEXT, at TEXT,
    PRIMARY KEY(person,generation,ref));
"""


def permissions(role, case):
    verbs = {op for who, op, _, _ in STEPS.get(case, ()) if role == who}
    if case == "H001" and role == "R08":
        verbs.add("assignFollowUp")
    if case in ROUTES:
        verbs.add("acknowledgeSheet" if role == "R19" else "issueSheet")
    return READ | {"attachment", "epcFile", "epcHistory"} | verbs


def store_file(db, record, previews):
    scope, fields = record["scope"], record["fields"]
    case, role, key = fields["epcCase"], fields["recipientRole"], fields["pdfDigest"]
    project = scope["project"]
    require(scope["object_type"] == "epc" and case in AUDIENCES)
    require(role in AUDIENCES[case] and fields["id"] == f"{project}-{case}-{role}")
    require(fields["revision"] == scope["revision"] and scope["status"] == "approved")
    require(re.fullmatch("[a-f0-9]{64}", key) and previews is not None)
    name = (project + "-risk.pdf" if case == "RISK-3D"
            else f"{project}-EPC-{DOCUMENTS[case][role]}-R00.pdf")
    require(fields["document"] == name and not any(
        word in field.casefold() for field in fields for word in ("price", "amount", "cost", "цена", "стоимость")))
    if case in STEPS:
        require(fields["supplier"] == scope["organization"] == "V01" and
                fields["line"] == project + "-S001" and fields["sourceId"] == project + "-T000001")
        require(all(re.fullmatch("[a-f0-9]{64}", fields["evidence" + str(i)]) for i in range(len(STEPS[case]))))
    folder = previews.parent / "files"
    path = folder / (key + ".pdf")
    require(folder.resolve() == previews.parent.resolve() / "files" and path.resolve().parent == folder.resolve())
    require(path.is_file() and 1 <= path.stat().st_size <= 8388608)
    data = path.read_bytes()
    require(data.startswith(b"%PDF-") and hashlib.sha256(data).hexdigest() == key)
    if case in ROUTES:
        require(fields["recipient"] == project + "-R19" and fields["exchange"] == ROUTES[case][1])
        if case == "SITE-02":
            require(fields.get("transmissionId") == "TR-SITE-02" and
                    not {"sheetRevision", "sheet", "xMM"}.intersection(fields))
        if role == "R19":
            db.execute("INSERT OR IGNORE INTO epc_gates VALUES(?)", (digest(scope),))
    db.execute("INSERT OR IGNORE INTO epc_files VALUES(?,?,?)", (digest(scope), key, data))


def check_rule(db, ref, role, primary, fields, actions, proposal):
    if not db.execute("SELECT 1 FROM epc_files WHERE ref=?", (ref,)).fetchone():
        if "exchangeExtract" in actions:
            from .dispatch import check_assignment
            check_assignment(db, ref, role, primary, fields, actions, proposal)
            return True
        require(role not in DIRECT and primary not in DIRECT)
        return False
    attrs = {k: json.loads(v) for k, v in db.execute("SELECT field,value FROM attributes WHERE ref=?", (ref,))}
    case = attrs["epcCase"]
    if case in ROUTES and role == "R19":
        require(proposal["account"] == attrs["recipient"])
    require(role == primary == attrs["recipientRole"] and role in AUDIENCES[case])
    require(fields == attrs.keys() and actions <= permissions(role, case) and "card" in actions)
    require(not proposal.get("reports") and not proposal.get("create"))
    return True


def _status(case, fields, events):
    n = len(events)
    if case == "DEV-04":
        return dict(current=fields["corrected"] if n >= 3 else fields["offered"],
                    effectiveRevision="01" if n >= 3 else "00", due=fields["due"],
                    pending=n < 3, orderLinked=n == 4)
    if case == "NCR-07":
        return dict(packagesReceived=2 if n >= 3 else int(n > 0), accepted=n >= 4,
                    blocked=n < 4, issued=n >= 5, installed=n >= 6)
    return {}


def _notice(db, person, generation, role, ref, op, body, fields):
    project, case = body["project"], fields["epcCase"]
    sender, code = ROUTES[case]
    destination = fields["recipient"]
    target = db.execute("""SELECT person,generation FROM principals JOIN users USING(name)
                         WHERE name=? AND role='R19'""", (destination,)).fetchone()
    allowed(target)
    recipient, epoch = target
    if role == sender:
        allowed(person != recipient)
    else:
        allowed(person == recipient and generation == epoch and role == "R19")
    target_ref = db.execute("""SELECT DISTINCT g.ref FROM proposals p JOIN permissions g ON p.id=g.proposal
        JOIN attributes a ON g.ref=a.ref AND a.field='binding'
        JOIN epc_files f ON g.ref=f.ref JOIN epc_gates t ON t.ref=f.ref
        WHERE p.project=? AND p.person=? AND p.generation=? AND p.state='active' AND g.action='acknowledgeSheet'
        AND a.value=? AND f.sha=?""", (project, recipient, epoch, json.dumps(fields["binding"]),
                                        fields["pdfDigest"])).fetchall()
    if not target_ref and op == "epcHistory" and role == sender:
        return dict(events=[], state={}, next=None)
    allowed(len(target_ref) == 1)
    key = (target_ref[0][0], recipient, epoch)
    row = db.execute("SELECT sender,issued,acknowledged FROM epc_notices WHERE ref=? AND recipient=? AND generation=?",
                     key).fetchone()
    base = {"action", "generation", "ref", "project"}
    if op == "epcHistory":
        allowed(body.keys() == base)
        events = [json.loads(x) for x in row[1:] if x] if row else []
        action = None
        if not row and role == sender:
            action = "issueSheet"
        elif row and not row[2] and role == "R19":
            action = "acknowledgeSheet"
        return dict(events=events, state={}, next=action)
    specific = ("sheetRevision", "xMM") if case == "OP-17" else ("transmissionId",)
    expected = {k: fields[k] for k in ("binding", "recipient", "pipe", "pdfDigest", *specific)}
    allowed(body.keys() == base | expected.keys() and all(body[k] == v for k, v in expected.items()))
    if case == "OP-17":
        allowed(type(body["xMM"]) is int)
    allowed(db.execute("SELECT 1 FROM epc_delivery WHERE person=? AND generation=? AND ref=? AND sha=?",
                       (person, generation, ref, fields["pdfDigest"])).fetchone())
    event = dict(expected, action=op, role=role, source=code, at=stamp(), project=project, epoch=epoch)
    if op == "issueSheet":
        allowed(role == sender)
        if row:
            allowed(row[0] == person)
            return json.loads(row[1])
        db.execute("INSERT INTO epc_notices VALUES(?,?,?,?,?,NULL)", (*key, person, json.dumps(event)))
    else:
        allowed(op == "acknowledgeSheet" and row and role == "R19" and row[0] != person and ref == key[0])
        if row[2]:
            return json.loads(row[2])
        db.execute("UPDATE epc_notices SET acknowledged=? WHERE ref=? AND recipient=? AND generation=?",
                   (json.dumps(event), *key))
    return event


def _followup(db, account, body, ref, fields):
    from datetime import date

    person, epoch, role = account
    project, op = body["project"], body["action"]
    base = {"project", "generation", "action", "ref"}
    key = digest([project, fields["binding"], fields["pdfDigest"]])
    if op == "epcHistory":
        allowed(body.keys() == base)
        entries = db.execute("""SELECT f.event FROM epc_followups f
            JOIN principals a ON a.person=f.manager AND a.generation=f.epoch
            JOIN principals b ON b.person=f.assignee AND b.generation=f.version
            WHERE f.item=? AND ? IN (f.manager,f.assignee) ORDER BY f.rowid""", (key, person))
        events = [json.loads(v) for v, in entries]
        right = db.execute("""SELECT 1 FROM permissions g JOIN proposals p ON g.proposal=p.id
            WHERE p.person=? AND p.generation=? AND p.project=? AND p.state='active'
            AND g.ref=? AND g.action='assignFollowUp'""", (person, epoch, project, ref)).fetchone()
        return dict(events=events, state=dict(issue=fields["issue"], originalDue=fields["due"],
                    issueState=fields["issueState"]), next="assignFollowUp" if right and not events else None)

    allowed(role == "R08" and op == "assignFollowUp" and body.keys() == base | {
        "assignee", "priority", "resource", "deadline", "pdfDigest", "binding"})
    allowed(body["pdfDigest"] == fields["pdfDigest"] and body["binding"] == fields["binding"])
    allowed(identifier(body["assignee"]) and exact(body["resource"]) and body["priority"] in ("high", "normal"))
    allowed(exact(body["deadline"]) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", body["deadline"]))
    try:
        allowed(date.fromisoformat(body["deadline"]) > date.fromisoformat(fields["due"]))
    except ValueError:
        allowed(False)
    allowed(db.execute("SELECT 1 FROM epc_delivery WHERE person=? AND generation=? AND ref=? AND sha=?",
                       (person, epoch, ref, fields["pdfDigest"])).fetchone())
    assignee, version, primary = identity(db, body["assignee"])
    allowed(primary == "R05" and person != assignee)
    target = db.execute("""SELECT a.ref FROM attributes a JOIN epc_files f ON a.ref=f.ref
        JOIN attributes b ON b.ref=a.ref AND b.field='recipientRole' AND b.value=?
        WHERE a.field='binding' AND a.value=? AND f.sha=?""",
        (json.dumps(primary), json.dumps(fields["binding"]), fields["pdfDigest"])).fetchall()
    allowed(len(target) == 1)
    for permission in ("card", "epcFile", "epcHistory"):
        grants(db, assignee, version, project, permission, target[0][0])
    old = db.execute("SELECT assignee,version,event FROM epc_followups WHERE item=? AND manager=? AND epoch=?",
                     (key, person, epoch)).fetchone()
    if old:
        event = json.loads(old[2])
        allowed(old[:2] == (assignee, version) and all(event[k] == body[k] for k in body.keys() - base))
        return event
    event = {k: body[k] for k in body.keys() - base}
    manager = db.execute("SELECT name FROM principals WHERE person=?", (person,)).fetchone()[0]
    event.update(manager=manager, action=op, role=role, source="11.07", issue=fields["issue"],
                 originalDue=fields["due"], at=stamp())
    db.execute("INSERT INTO epc_followups VALUES(?,?,?,?,?,?)",
               (key, person, epoch, assignee, version, json.dumps(event)))
    return event


def command(db, identity, body):
    person, generation, role = identity
    op, project, ref = body["action"], body["project"], body.get("ref")
    allowed(identifier(ref))
    rights = grants(db, person, generation, project, op, ref)
    fields = next(project_rows(db, rights))["fields"]
    case = fields.get("epcCase")
    allowed(case in AUDIENCES and role == fields["recipientRole"])
    base = {"action", "generation", "project", "ref"}
    if op == "epcFile":
        allowed(body.keys() == base | {"revision", "sha256"})
        allowed(body["revision"] == fields["revision"] and body["sha256"] == fields["pdfDigest"])
        grants(db, person, generation, project, "attachment", ref, list(fields))
        row = db.execute("SELECT content FROM epc_files WHERE ref=? AND sha=?", (ref, body["sha256"])).fetchone()
        allowed(row and hashlib.sha256(row[0]).hexdigest() == body["sha256"])
        db.execute("INSERT OR IGNORE INTO epc_delivery VALUES(?,?,?,?,?)",
                   (person, generation, ref, body["sha256"], stamp()))
        return row[0]
    if case == "H001":
        return _followup(db, identity, body, ref, fields)
    if case in ROUTES:
        return _notice(db, person, generation, role, ref, op, body, fields)
    item = digest([project, case, fields["binding"]])
    existing = list(db.execute("SELECT actor,event FROM epc_events WHERE item=? ORDER BY step", (item,)))
    events = [json.loads(event) for _, event in existing]
    steps = STEPS.get(case, ())
    if op == "epcHistory":
        allowed(body.keys() == base)
        next_action = None
        if len(events) < len(steps) and steps[len(events)][0] == role:
            next_action = steps[len(events)][1]
        return dict(events=events, next=next_action, state=_status(case, fields, events))
    allowed(body.keys() == base | {"step", "binding"} and fields["binding"] == body["binding"])
    index = body["step"]
    allowed(type(index) is int and 0 <= index < len(steps) and index <= len(events))
    who, action, code, state = steps[index]
    allowed((role, op) == (who, action))
    if index < len(events):
        allowed(existing[index][0] == person and events[index]["action"] == action)
        return events[index]
    # A technical response must be reviewed by another person. Warehouse cannot clear a hold.
    if index:
        allowed(existing[-1][0] != person)
    if case == "NCR-07" and index == 3:
        allowed(person != existing[0][0] and fields["inspection"] == "IC-07" and fields["places"] == 2)
    if case == "DEV-04" and index == 2:
        allowed(fields["corrected"] == fields["required"] and fields["offered"] != fields["required"])
    event = dict(step=index, role=role, action=action, source=code, state=state, at=stamp(),
                 evidence=fields["evidence" + str(index)])
    db.execute("INSERT INTO epc_events VALUES(?,?,?,?)", (item, index, person, json.dumps(event)))
    return event


OPERATIONS = {"assignFollowUp", "epcFile", "epcHistory", "issueSheet", "acknowledgeSheet"} | {op for steps in STEPS.values() for _, op, _, _ in steps}
