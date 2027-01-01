"""Local escalation and resourcing of an approved risk. Its source remains immutable."""
import json
from .assignment_inventory import digest, encode, exact, stamp
from .assignments import allowed, grants, identifier, identity, project_rows
from .store import Forbidden
from .supply import day


SCHEMA = """
CREATE TABLE IF NOT EXISTS risk_changes(
 task TEXT, seq INTEGER, event TEXT NOT NULL, PRIMARY KEY(task,seq));
"""


def changes(db, key):
    return [json.loads(v[0]) for v in db.execute(
        "SELECT event FROM risk_changes WHERE task=? ORDER BY seq", (key,))]


def transition(db, account, body):
    person, epoch, role = account
    action, key = body["action"], body["id"]
    allowed(identifier(key) and exact(body["reason"]) and exact(body["date"]) and day(body["date"]) == body["date"])
    task = db.execute("""SELECT a.name,b.name,r.decided FROM risk_tasks r
        JOIN principals a ON a.person=r.author AND a.generation=r.author_epoch
        JOIN principals b ON b.person=r.manager AND b.generation=r.manager_epoch
        WHERE r.id=? AND r.ref=? AND ? IN (r.author,r.manager)""", (key, body["ref"], person)).fetchone()
    allowed(task and task[2] and task[0] != task[1])
    for name, duty in zip(task[:2], ("R05", "R08")):
        eligible(db, identity(db, name), body["project"], body["ref"], duty)
    history = changes(db, key)
    event_id = digest([person, epoch, body])
    if history and event_id == history[-1]["id"]:
        return history[-1]
    closing = len(history) % 2 == 0
    allowed((role, action) == (("R05", "closeRisk") if closing else ("R08", "reopenRisk")))
    allowed(body["parent"] == (history[-1]["id"] if history else key))
    now = stamp()
    allowed((history[-1]["date"] if history else task[2][:10]) <= body["date"] <= now[:10])
    event = dict(id=event_id, actor=task[0 if closing else 1], action=action, at=now,
                 date=body["date"], parent=body["parent"], reason=body["reason"], closed=closing)
    db.execute("INSERT INTO risk_changes VALUES(?,?,?)", (key, len(history), encode(event)))
    return event


def _approved_risks(db, project):
    """Map the business identifier of every approved risk in the project to its ref."""
    values = {}
    for ref, field, value in db.execute("""SELECT a.ref,a.field,a.value FROM attributes a
            JOIN resources r ON r.ref=a.ref
            WHERE r.project=? AND a.field IN ('id','status','risk')""", (project,)):
        values.setdefault(ref, {})[field] = json.loads(value)
    return {item["id"]: ref for ref, item in values.items()
            if item.get("status") == "approved" and item.get("risk") == 1}


def issue_links(db, account, project, rows=None):
    """Approved risks linked by identifier to the R05 issue cards the account may open."""
    person, generation, primary = account
    if primary != "R05":
        return []
    risks = _approved_risks(db, project)
    if rows is None:
        try:
            rows = list(project_rows(db, grants(db, person, generation, project, "card")))
        except (Forbidden, StopIteration):
            return []
    links = []
    for row in rows:
        fields = row["fields"]
        risk_id = fields.get("originalId")
        if fields.get("source") == "Issues" and risk_id in risks:
            links.append({"row": row["ref"], "risk": risks[risk_id], "id": risk_id})
    return links


def linked_issue(db, account, project, ref):
    """True when R05 may open an issue card naming this approved risk."""
    person, generation, primary = account
    if primary != "R05":
        return False
    risks = _approved_risks(db, project)
    risk_id = next((key for key, value in risks.items() if value == ref), None)
    if risk_id is None:
        return False
    try:
        rows = project_rows(db, grants(db, person, generation, project, "card"))
    except (Forbidden, StopIteration):
        return False
    return any(row["fields"].get("source") == "Issues"
               and row["fields"].get("originalId") == risk_id for row in rows)


def eligible(db, account, project, ref, role):
    person, generation, primary = account
    allowed(primary == role)
    try:
        rights = grants(db, person, generation, project, "escalate", ref, ["id", "status", "risk"])
        fields = next(project_rows(db, rights))["fields"]
        accepted = fields["status"] == "approved" and fields["risk"] == 1
    except (Forbidden, StopIteration, KeyError):
        accepted = False
    if not accepted and role == "R05":
        accepted = linked_issue(db, account, project, ref)
    allowed(accepted)


def command(db, account, body):
    person, epoch, role = account
    project, ref, action = body["project"], body.get("ref"), body["action"]
    allowed(role in ("R05", "R08") and identifier(ref))
    eligible(db, account, project, ref, role)
    base = {"project", "generation", "action", "ref"}
    if action == "riskHistory":
        allowed(body.keys() == base)
        rows = db.execute("""SELECT r.id,r.created,a.name,b.name,r.reason,r.due,
                r.decided,r.priority,r.resource,r.decision,r.deadline
            FROM risk_tasks r
            JOIN principals a ON a.person=r.author AND a.generation=r.author_epoch
            JOIN principals b ON b.person=r.manager AND b.generation=r.manager_epoch
            WHERE r.ref=? AND ? IN (r.author,r.manager) ORDER BY r.rowid DESC""", (ref, person))
        keys = ("id", "at", "from", "to", "reason", "due", "decided", "priority", "resource", "decision", "deadline")
        tasks = [dict(zip(keys, row)) for row in rows]
        for task in tasks:
            history = task["changes"] = changes(db, task["id"])
            task["closed"] = bool(history and history[-1]["closed"])
        return {"tasks": tasks}
    if action in ("closeRisk", "reopenRisk"):
        allowed(body.keys() == base | {"id", "parent", "date", "reason"})
        return transition(db, account, body)

    allowed(exact(body.get("reason")) and exact(body.get("due")) and day(body["due"]) == body["due"])
    if action == "escalate":
        allowed(role == "R05" and body.keys() == base | {"to", "reason", "due"} and identifier(body["to"]))
        recipient = identity(db, body["to"])
        eligible(db, recipient, project, ref, "R08")
        key = digest([person, epoch, ref, *recipient[:2], body["reason"], body["due"]])
        db.execute("""INSERT OR IGNORE INTO risk_tasks
            (id,ref,author,author_epoch,manager,manager_epoch,created,reason,due)
            VALUES(?,?,?,?,?,?,?,?,?)""", (key, ref, person, epoch, *recipient[:2], stamp(),
                                           body["reason"], body["due"]))
        return {"id": key}
    allowed(action == "allocate" and role == "R08" and body.keys() == base | {
        "id", "priority", "resource", "due", "reason"})
    allowed(identifier(body["id"]) and exact(body["resource"]) and body["priority"] in ("high", "normal"))
    item = db.execute("""SELECT priority,resource,decision,deadline FROM risk_tasks r
        JOIN principals p ON r.author=p.person AND r.author_epoch=p.generation
        WHERE r.id=? AND ref=? AND manager=? AND manager_epoch=?""",
                      (body["id"], ref, person, epoch)).fetchone()
    choice = (body["priority"], body["resource"], body["reason"], body["due"])
    allowed(item and (item[0] is None or item == choice))
    if item[0] is None:
        db.execute("""UPDATE risk_tasks SET priority=?,resource=?,decision=?,deadline=?,decided=?
            WHERE id=?""", (*choice, stamp(), body["id"]))
    return {"id": body["id"]}
