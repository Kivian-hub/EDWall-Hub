"""Local delivery of a pinned seven-register submission. No implicit rights or customer decision."""
import base64
import csv
import hashlib
import io
import json

from .assignment_inventory import digest, encode, exact, require, stamp
from .assignments import allowed, grants, identifier, project_rows

REGISTERS = ("Tags", "Equipment", "DocTag", "TagTag", "DocDoc", "TagProps", "EqProps")
SCHEMA = """
CREATE TABLE IF NOT EXISTS ds_bundles(
 project TEXT, package TEXT, revision TEXT, previous TEXT, manifest TEXT, basis TEXT,
 PRIMARY KEY(project,package));
CREATE TABLE IF NOT EXISTS ds_registers(
 project TEXT, package TEXT, name TEXT, content BLOB, PRIMARY KEY(project,package,name));
CREATE TABLE IF NOT EXISTS ds_events(
 project TEXT, package TEXT, step INTEGER, event TEXT, PRIMARY KEY(project,package,step));
"""
# Each duty has its own grant, independent of the ability to read a report.
DUTY = {"R11": "submit", "R03": "prepare", "R06": "technical_decision", "R05": "release", "R14": "return"}
FLOW = (("R11", "submit"), ("R03", "check"), ("R06", "verify"), ("R05", "release"),
        ("R03", "deliver"), ("R14", "receipt"))


def inventory(project, package, registers):
    require(set(registers) == set(REGISTERS) and identifier(package) and package.startswith(project + "-"))
    pins = {}
    for name, data in registers.items():
        require(isinstance(data, bytes) and 0 < len(data) <= 8_388_608)
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";", strict=True))
        require(len(rows) > 1 and len(rows[0]) >= 3)
        require(all(len(row) == len(rows[0]) and row[0] == package and row[1] == package.split("-")[-1]
                    for row in rows[1:]))
        pins[name] = dict(rows=len(rows)-1, sha256=hashlib.sha256(data).hexdigest())
    return pins


def receive(db, project, fields, payload):
    """An assigned author supplies the exact files for a reviewed manifest."""
    package, revision, previous = (fields[k] for k in ("package", "revision", "previous"))
    allowed(identifier(package) and identifier(revision) and identifier(previous))
    allowed(package.endswith("-" + revision + "-" + package.split("-")[-1]))
    allowed(isinstance(payload, dict) and set(payload) == set(REGISTERS))
    try:
        registers = {k: base64.b64decode(v, validate=True) for k, v in payload.items()}
        manifest = inventory(project, package, registers)
    except (ValueError, TypeError, csv.Error):
        allowed(False)
    allowed(digest(manifest) == fields["manifest"])
    parent = "-"
    if previous != "initial":
        event = db.execute("SELECT event FROM ds_events WHERE project=? AND package=? AND step=5",
                           (project, previous)).fetchone()
        allowed(event and previous.split("-")[-1] == package.split("-")[-1])
        receipt = json.loads(event[0])
        allowed(receipt["outcome"] == "returned" and receipt["basis"] == fields["response"])
        allowed(receipt["manifest"] != fields["manifest"] and revision > receipt["revision"])
        prior = db.execute("SELECT content FROM ds_registers WHERE project=? AND package=? ORDER BY name",
                           (project, previous))
        # A new package identifier alone does not correct a finding.
        allowed(any(bytes(raw).replace(previous.encode(), package.encode()) != registers[name]
                    for (raw,), name in zip(prior, sorted(registers), strict=True)))
        parent = receipt["id"]
    else:
        allowed(fields["response"] == "-")
    key = (project, package)
    old = db.execute("SELECT manifest FROM ds_bundles WHERE project=? AND package=?", key).fetchone()
    if old:
        allowed(old[0] == encode(manifest))
        return parent
    allowed(not db.execute("SELECT 1 FROM ds_bundles WHERE project=? AND previous=? AND substr(package,-1)=?",
                           (project, previous, package[-1])).fetchone())
    db.execute("INSERT INTO ds_bundles VALUES(?,?,?,?,?,?)",
               (*key, revision, previous, encode(manifest), fields["response"]))
    db.executemany("INSERT INTO ds_registers VALUES(?,?,?,?)",
                   [(*key, name, data) for name, data in registers.items()])
    return parent


def command(db, account, body):
    actor, epoch, role = account
    project, ref = body.get("project"), body.get("ref")
    allowed(role in DUTY and identifier(ref) and identifier(project))
    rights = grants(db, actor, epoch, project, DUTY[role], ref)
    fields = next(project_rows(db, rights))["fields"]
    allowed(fields.get("source") == "DS / Delivery")
    package = fields.get("package")
    scope = json.loads(db.execute("SELECT label FROM resources WHERE ref=?", (ref,)).fetchone()[0])
    allowed(identifier(package) and package == scope["package"] and scope["organization"] == package.split("-")[-1])
    allowed(scope["revision"] == fields.get("revision") and fields.get("manifest"))
    key = (project, package)
    base = {"project", "action", "ref", "generation"}
    submit = body["action"] == "dsSubmit"
    if submit:
        allowed(role == "R11" and body.keys() == base | {"files"})
        parent = receive(db, project, fields, body["files"])
    record = db.execute("SELECT revision,previous,manifest FROM ds_bundles WHERE project=? AND package=?",
                        key).fetchone()
    allowed(record and record[0] == fields["revision"])
    manifest = json.loads(record[2])
    pin = digest(manifest)
    allowed(fields["manifest"] == pin)
    events = [json.loads(row[0]) for row in db.execute(
        "SELECT event FROM ds_events WHERE project=? AND package=? ORDER BY step", key)]
    allowed(len(events) >= {"R11": 0, "R03": 1, "R06": 2, "R05": 3, "R14": 5}[role])
    if body["action"] == "dsTrail":
        allowed(body.keys() == base)
        result = dict(package=package, previous=record[1], revision=record[0], manifest=manifest,
                      events=events, next=None)
        if len(events) < len(FLOW) and FLOW[len(events)][0] == role:
            result["next"] = FLOW[len(events)][1]
        # Internal technical notes are not part of a contractor or customer delivery.
        if role in ("R11", "R14"):
            result["events"] = [{k: v for k, v in row.items() if k not in ("actor", "reason")}
                                for row in events if row["move"] in ("submit", "deliver", "returned", "accepted")]
        return result
    files = {name: data for name, data in db.execute(
        "SELECT name,content FROM ds_registers WHERE project=? AND package=?", key)}
    allowed(len(files) == len(REGISTERS) and all(
        hashlib.sha256(data).hexdigest() == manifest[name]["sha256"] for name, data in files.items()))
    if body["action"] == "dsRead":
        allowed(body.keys() == base and role in ("R11", "R03", "R14"))
        return dict(package=package, revision=record[0], manifest=manifest,
                    files={k: base64.b64encode(v).decode("ascii") for k, v in files.items()})
    if submit:
        step, move, proof, reason = 0, "submit", fields["response"], package
    else:
        allowed(body["action"] == "dsMove" and body.keys() == base | {
            "step", "move", "manifest", "basis", "reason"})
        allowed(body["manifest"] == pin)
        step, move, proof, reason = (body[k] for k in ("step", "move", "basis", "reason"))
        allowed(type(step) is int and 1 <= step <= len(events) and step < len(FLOW))
        allowed(exact(proof) and proof != "-" and exact(reason))
        parent = events[step-1]["id"]
    duty, expected = FLOW[step]
    allowed(role == duty and (move in ("returned", "accepted") if step == 5 else move == expected))
    if step < len(events):
        last = events[step]
        allowed((last["actor"], last["move"], last["basis"], last["reason"]) == (actor, move, proof, reason))
        return last
    allowed(all(e["actor"] != actor or e["role"] == role for e in events))
    if step in (1, 2, 3):
        allowed(proof == fields.get("evidence"))
    if step == 4:
        allowed(events[3]["move"] == "release" and proof == events[3]["id"] and events[1]["actor"] == actor)
    if step == 5:
        allowed(identifier(proof) and proof.startswith(project + "-"))
    event = dict(package=package, revision=record[0], manifest=pin, actor=actor, role=role, step=step,
                 at=stamp(), move=move, parent=parent, basis=proof, reason=reason, outcome=move)
    event["id"] = digest(event)
    db.execute("INSERT INTO ds_events VALUES(?,?,?,?)", (*key, step, encode(event)))
    return event
