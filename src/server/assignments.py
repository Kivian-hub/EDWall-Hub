"""Account-bound grants on locally reviewed Hub references. No client-supplied identity."""
import json
import re

from .assignment_inventory import (PROFILES, check_grant, digest, encode, exact, require,
                                   resource, stamp)
from .store import Forbidden, Conflict

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS principals(
  name TEXT PRIMARY KEY, person TEXT UNIQUE NOT NULL, generation INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS authorities(
  project TEXT, person TEXT, duty TEXT, PRIMARY KEY(project,person,duty));
CREATE TABLE IF NOT EXISTS resources(
  ref TEXT PRIMARY KEY, project TEXT NOT NULL, label TEXT NOT NULL, content_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attributes(
  ref TEXT, field TEXT, value TEXT NOT NULL, PRIMARY KEY(ref,field));
CREATE TABLE IF NOT EXISTS projection_jobs(
    id TEXT PRIMARY KEY, person TEXT, epoch INTEGER, project TEXT, ref TEXT, names TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS saved_views(
    id TEXT PRIMARY KEY, project TEXT, owner TEXT, epoch INTEGER, spec TEXT, pins TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS previews(
    checksum TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS analytics_rights(
    proposal TEXT, kind TEXT, PRIMARY KEY(proposal,kind));
CREATE TABLE IF NOT EXISTS issued_views(
    view TEXT PRIMARY KEY, proposal TEXT NOT NULL, publisher TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS distribution(
    view TEXT, person TEXT, epoch INTEGER, at TEXT, PRIMARY KEY(view,person,epoch));
CREATE TABLE IF NOT EXISTS proposals(
  id TEXT PRIMARY KEY, person TEXT, project TEXT, generation INTEGER, spec TEXT,
  state TEXT, approved TEXT, applied TEXT);
CREATE TABLE IF NOT EXISTS permissions(
  proposal TEXT, ref TEXT, action TEXT, fields TEXT, PRIMARY KEY(proposal,ref,action));
CREATE INDEX IF NOT EXISTS visible ON proposals(person,project,state,generation);
CREATE TABLE IF NOT EXISTS assignment_restores(
 prior TEXT PRIMARY KEY, replacement TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS security_log(
  id INTEGER PRIMARY KEY, at TEXT, actor TEXT, operation TEXT, proposal TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS supply_messages(
    id TEXT PRIMARY KEY, actor TEXT, source TEXT, recipient TEXT, epoch INTEGER,
    recipient_ref TEXT, kind TEXT, sent TEXT, due TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS risk_tasks(
    id TEXT PRIMARY KEY, ref TEXT NOT NULL, author TEXT, author_epoch INTEGER, manager TEXT,
    manager_epoch INTEGER, created TEXT, reason TEXT, due TEXT, decided TEXT, priority TEXT,
    resource TEXT, decision TEXT, deadline TEXT);
CREATE TABLE IF NOT EXISTS decisions(
    case_id TEXT, step INTEGER, data TEXT NOT NULL, PRIMARY KEY(case_id,step));
COMMIT;
"""


def allowed(test):
    if not test:
        raise Forbidden


def initialize(store):
    with store.connect() as db:
        from . import dispatch, assigned_intake, backup_check, epc, handover_status, project_setup, submissions
        from . import audit_delivery, risk_tasks, supply_workflow, training_builds
        db.executescript(SCHEMA.replace("COMMIT;", epc.SCHEMA + submissions.SCHEMA + backup_check.SCHEMA
                                        + project_setup.SCHEMA + assigned_intake.SCHEMA + handover_status.SCHEMA
                                        + training_builds.SCHEMA + risk_tasks.SCHEMA + audit_delivery.SCHEMA
                                        + dispatch.SCHEMA + supply_workflow.SCHEMA + "COMMIT;"))


def identity(db, user):
    row = db.execute("SELECT person,generation,role FROM principals JOIN users USING(name) WHERE name=?",
                     (user,)).fetchone()
    allowed(row and row[2] in PROFILES)
    return row


def register(db, record):
    require(isinstance(record, dict) and record.keys() == {"scope", "fields"})
    label, fields = record["scope"], record["fields"]
    ref = resource(label, fields)
    entry = (ref, label["project"], encode(label), digest(fields))
    prev = db.execute("SELECT * FROM resources WHERE ref=?", (ref,)).fetchone()
    if prev:
        if prev != entry:
            raise Conflict("revision_conflict")
        return ref
    db.execute("INSERT INTO resources VALUES(?,?,?,?)", entry)
    db.executemany("INSERT INTO attributes VALUES(?,?,?)",
                   ((ref, key, encode(value)) for key, value in fields.items()))
    return ref


def stage(store, catalog, *, previews=None, _db=None):
    """Local operator only. Stage immutable labels and proposals, with no implied activation."""
    from . import epc
    require(catalog.keys() - {"startup"} == {"project", "authorities", "records", "proposals"})
    require(type(catalog.get("startup", False)) is bool)
    project = catalog["project"]
    require(exact(project))
    result = []
    from contextlib import nullcontext
    with (store.connect() if _db is None else nullcontext(_db)) as db:
        if _db is None:
            db.execute("BEGIN IMMEDIATE")
        for user in catalog["authorities"]:
            person, _, role = identity(db, user)
            require(role in ("R05", "R17"))
            db.execute("INSERT OR IGNORE INTO authorities VALUES(?,?,?)", (project, person, role))
        for record in catalog["records"]:
            require(record["scope"]["project"] == project)
            require(all(map(identifier, record["scope"].values())) and all(map(identifier, record["fields"])))
            register(db, record)
            if "epcCase" in record["fields"]:
                epc.store_file(db, record, previews)
            if "sourceFiles" in record["fields"]:
                from . import source_documents
                source_documents.stage(db, record, previews)
            pin = record["fields"].get("modelPreview")
            if pin is not None:
                import hashlib
                require(record["scope"]["object_type"] == "dashboard" and record["scope"]["status"] == "approved")
                require(isinstance(pin, str) and re.fullmatch("[a-f0-9]{64}", pin) and previews)
                path = previews / (pin + ".png")
                require(path.resolve().parent == previews.resolve() and 0 < path.stat().st_size <= 8388608)
                data = path.read_bytes()
                require(data.startswith(b"\x89PNG\r\n\x1a\n") and hashlib.sha256(data).hexdigest() == pin)
                db.execute("INSERT OR IGNORE INTO previews VALUES(?,?)", (pin, data))
        for item in catalog["proposals"]:
            require(item.keys() - {"create", "reports"} == {"account", "role", "grants"} and item["grants"])
            require(isinstance(item.get("reports", []), list) and isinstance(item.get("create", []), list))
            require(set(item.get("create", [])) <= {"view", "report", "chart"})
            person, generation, primary = identity(db, item["account"])
            role = item["role"]
            require(role in PROFILES and (primary == "R17") == (role == "R17"))
            spec = encode(item)
            key = digest([project, person, generation, item])
            result.append(key)
            if db.execute("SELECT 1 FROM proposals WHERE id=?", (key,)).fetchone():
                continue
            db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,'pending',NULL,NULL)",
                       (key, person, project, generation, spec))
            db.executemany("INSERT INTO analytics_rights VALUES(?,?)",
                           ((key, kind) for kind in item.get("create", [])))
            for rule in item["grants"]:
                require(rule.keys() == {"scope", "actions", "fields"})
                scope = rule["scope"]
                require(scope["project"] == project)
                ref = digest(scope)
                require(db.execute("SELECT 1 FROM resources WHERE ref=? AND label=?",
                                   (ref, encode(scope))).fetchone())
                for values in (rule["actions"], rule["fields"]):
                    require(isinstance(values, list) and all(map(exact, values)) and len(set(values)) == len(values))
                fields, actions = set(rule["fields"]), set(rule["actions"])
                if not epc.check_rule(db, ref, role, primary, fields, actions, item):
                    check_grant(role, scope, actions, fields)
                if "source" in fields and db.execute(
                    "SELECT 1 FROM attributes WHERE ref=? AND field='source' AND value=?",
                    (ref, encode("DS / Delivery"))).fetchone():
                    from .submissions import DUTY
                    require(role == primary and role in DUTY and DUTY[role] in actions)
                    require({"package", "revision", "manifest"} <= fields)
                    if primary == "R11":
                        require({"previous", "response"} <= fields)
                    if primary in ("R03", "R05", "R06"):
                        require("evidence" in fields)
                if "escalate" in actions:
                    require(primary in ("R05", "R08") and {"id", "status", "risk"} <= fields)
                if "distribute" in actions:
                    require(primary == "R05" and role == "R08")
                require(fields <= {v[0] for v in db.execute("SELECT field FROM attributes WHERE ref=?", (ref,))})
                db.executemany("INSERT INTO permissions VALUES(?,?,?,?)",
                               ((key, ref, action, encode(sorted(fields))) for action in actions))
        if catalog.get("startup"):
            from . import project_setup
            project_setup.stage(db, catalog, result)
    return result


def authority(db, project, actor, duty):
    allowed(db.execute("SELECT 1 FROM authorities WHERE project=? AND person=? AND duty=?",
                       (project, actor, duty)).fetchone())


def manage(db, actor, role, body):
    op = body["action"]
    duty = "R17" if op == "apply" else "R05"
    allowed(role == duty and body.keys() == {"action", "project", "proposal", "reason"})
    project, key, reason = body["project"], body["proposal"], body["reason"]
    allowed(all(map(exact, (project, key, reason))))
    authority(db, project, actor, duty)
    if op in ("authorize", "apply", "restore"):
        allowed(not db.execute("SELECT 1 FROM project_plans WHERE project=? AND opening IS NULL",
                               (project,)).fetchone())
    if op == "restore":
        prior = db.execute("""SELECT p.person, a.generation, p.spec FROM proposals p
            JOIN principals a ON a.person=p.person JOIN users u ON a.name=u.name
            WHERE p.id=? AND p.project=? AND p.state='revoked' AND p.applied IS NOT NULL
              AND p.person<>? AND a.generation>p.generation
              AND NOT EXISTS (SELECT 1 FROM assignment_restores r WHERE r.prior=p.id)
              AND NOT EXISTS (SELECT 1 FROM proposals n WHERE n.person=p.person AND n.project=p.project
                AND n.spec=p.spec AND n.rowid>p.rowid)""", (key, project, actor)).fetchone()
        allowed(prior)
        person, epoch, raw = prior
        new = digest([project, person, epoch, json.loads(raw)])
        allowed(not db.execute("SELECT 1 FROM proposals WHERE id=?", (new,)).fetchone())
        db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,'approved',?,NULL)",
                   (new, person, project, epoch, raw, actor))
        db.execute("INSERT INTO permissions SELECT ?,ref,action,fields FROM permissions WHERE proposal=?",
                   (new, key))
        db.execute("INSERT INTO analytics_rights SELECT ?,kind FROM analytics_rights WHERE proposal=?",
                   (new, key))
        db.execute("INSERT INTO assignment_restores VALUES(?,?)", (key, new))
        db.execute("INSERT INTO security_log(at,actor,operation,proposal,reason) VALUES(?,?,?,?,?)",
                   (stamp(), actor, op, new, reason))
        return {"ok": True, "proposal": new}
    row = db.execute("""SELECT p.person,state,approved,applied FROM proposals p
                        JOIN principals a ON a.person=p.person AND a.generation=p.generation
                        WHERE id=? AND project=?""", (key, project)).fetchone()
    allowed(row and row[0] != actor)
    person, state, owner, operator = row
    if op == "authorize":
        allowed(state == "pending")
        db.execute("UPDATE proposals SET state='approved',approved=? WHERE id=?", (actor, key))
    elif op == "apply":
        from .project_setup import assignment, may_apply
        allowed(state == "approved" and owner and owner != actor)
        allowed(may_apply(assignment(db, project), actor, person))
        db.execute("UPDATE proposals SET state='active',applied=? WHERE id=?", (actor, key))
        from .reports import issue
        issue(db, key, owner)
    else:
        # Revoke just this proposal. Invalidate every link and job for the account.
        allowed(op == "revoke" and state in ("active", "approved", "pending"))
        db.execute("UPDATE proposals SET state='revoked' WHERE id=?", (key,))
        db.execute("DELETE FROM projection_jobs WHERE person=?", (person,))
        db.execute("UPDATE principals SET generation=generation+1 WHERE person=?", (person,))
        db.execute("UPDATE proposals SET generation=generation+1 WHERE person=? AND state='active'", (person,))
    db.execute("INSERT INTO security_log(at,actor,operation,proposal,reason) VALUES(?,?,?,?,?)",
               (stamp(), actor, op, key, reason))
    return {"ok": True}


def menu(db, actor, generation, role):
    projects = [x[0] for x in db.execute("""SELECT DISTINCT project FROM proposals
        WHERE person=? AND generation=? AND state='active' ORDER BY project""", (actor, generation))]
    queue = []
    operators = {}
    if role == "R17":
        from .project_setup import assignment, may_apply
        operators = {project: assignment(db, project) for project, in db.execute(
            "SELECT project FROM authorities WHERE person=? AND duty='R17' ORDER BY project", (actor,))}
    if role in ("R05", "R17"):
        for key, project, state, spec, target in db.execute("""SELECT id,p.project,state,spec,p.person FROM proposals p
            JOIN authorities a ON p.project=a.project JOIN principals t ON p.person=t.person
            WHERE a.person=? AND a.duty=? AND p.person<>a.person AND p.generation=t.generation
            AND state<>'revoked' ORDER BY p.rowid""", (actor, role)):
            if role == "R05":
                queue.append(dict(id=key, project=project, state=state, request=json.loads(spec)))
            elif state == "approved" and may_apply(operators[project], actor, target):
                queue.append(dict(id=key, project=project, state=state))
    if role == "R05":
        revoked = db.execute("""SELECT p.id,p.project,p.spec FROM proposals p
            JOIN authorities a ON a.project=p.project AND a.duty='R05'
            JOIN principals t ON t.person=p.person
            WHERE a.person=? AND p.person<>a.person AND p.state='revoked' AND p.applied IS NOT NULL
              AND t.generation>p.generation AND NOT EXISTS (SELECT 1 FROM assignment_restores r WHERE r.prior=p.id)
              AND NOT EXISTS (SELECT 1 FROM proposals n WHERE n.person=p.person AND n.project=p.project
                AND n.spec=p.spec AND n.rowid>p.rowid) ORDER BY p.rowid""", (actor,))
        for key, project, raw in revoked:
            queue.append(dict(id=key, project=project, state="revoked", request=json.loads(raw)))
    allowed(projects or queue or db.execute("SELECT 1 FROM authorities WHERE person=?", (actor,)).fetchone())
    result = dict(projects=projects, queue=queue, generation=generation)
    if role == "R05":
        from . import project_setup
        plans = project_setup.plans(db, actor)
        if plans:
            result["plans"] = plans
    if role == "R17":
        result["technical"] = []
        for project, selected in operators.items():
            status = technical_status(db, project)
            if selected and selected[0] == actor:
                status["opening"] = selected[1]
            result["technical"].append(status)
    return result


def technical_status(db, project):
    """Do not return account names, free text, document IDs or global log offsets."""
    journal = db.execute("""SELECT l.at,l.operation,substr(l.proposal,1,12) FROM security_log l
        JOIN proposals p ON p.id=l.proposal WHERE p.project=? ORDER BY l.id DESC LIMIT 100""", (project,))
    jobs = db.execute("SELECT count(*) FROM projection_jobs WHERE project=?", (project,)).fetchone()[0]
    return dict(project=project, jobs=jobs, events=[dict(at=at, action=op, request=ref) for at, op, ref in journal])


def grants(db, person, generation, project, action, ref=None, fields=None):
    """Resolve the permission first. Only then look up the selected columns of that reference."""
    allowed(identifier(project) and exact(action) and (ref is None or exact(ref)))
    if fields is not None:
        allowed(isinstance(fields, list) and fields and all(map(exact, fields)))
    rows = db.execute("""SELECT g.ref,g.fields,p.id FROM proposals p JOIN permissions g ON g.proposal=p.id
        WHERE p.person=? AND p.generation=? AND p.project=? AND p.state='active'
        AND p.approved<>p.applied AND p.approved<>p.person AND p.applied<>p.person
        AND g.action=? AND (? IS NULL OR g.ref=?)
        AND (NOT EXISTS(SELECT 1 FROM epc_gates WHERE ref=g.ref)
             OR EXISTS(SELECT 1 FROM epc_notices n WHERE n.ref=g.ref AND n.recipient=p.person
                       AND n.generation=p.generation))
        ORDER BY g.ref, p.id""",
        (person, generation, project, action, ref, ref))
    found = {}
    for key, names, proposal in rows:
        names = json.loads(names)
        if fields is None or set(fields) <= set(names):
            found.setdefault(key, (fields or names, proposal))
    allowed(found)
    return found


def project_rows(db, permitted, cutoff=None):
    for key, (names, proposal) in permitted.items():
        row = db.execute("""SELECT field,value FROM attributes WHERE ref=?
                            AND field IN (SELECT value FROM json_each(?))""", (key, encode(names)))
        values = {name: json.loads(value) for name, value in row}
        allowed(values.keys() == set(names))
        if "currentSerial" in values:
            from .handover_status import current
            current(db, key, values, cutoff)
        if isinstance(values.get("event"), str) and values["event"].startswith(("Restore {", "Service {")):
            from .backup_check import observed
            values["event"] = observed(db, proposal, values["event"])
        yield dict(ref=key, fields=values)


def command(db, identity_data, body):
    actor, generation, role = identity_data
    op = body.get("action")
    allowed(isinstance(op, str))
    if op == "menu":
        allowed(body.keys() == {"action"})
        return menu(db, actor, generation, role)
    if op in ("authorize", "apply", "revoke", "restore"):
        return manage(db, actor, role, body)
    if body.get("version") == "scope-1":
        from .projections import addressed
        return addressed(db, actor, generation, body)
    allowed(body.get("generation") == generation and type(body["generation"]) is int)
    allowed(identifier(body.get("project")))
    from . import epc
    if op in ("dispatchDesk", "dispatchIssue", "dispatchReceive"):
        from . import dispatch
        return dispatch.command(db, identity_data, body)
    if op == "sourceFile":
        from . import source_documents
        return source_documents.command(db, identity_data, body)
    if op in ("receiveHandover", "handoverStatus"):
        from . import handover_status
        return handover_status.command(db, identity_data, body)
    if op == "createProject":
        from . import project_setup
        return project_setup.create(db, identity_data, body)
    if op in ("receiveInventory", "inventoryReceipt"):
        from . import assigned_intake
        return assigned_intake.command(db, identity_data, body)
    if op in ("backupTest", "backupHistory"):
        from . import backup_check
        return backup_check.command(db, identity_data, body)
    if op in ("dsSubmit", "dsRead", "dsTrail", "dsMove"):
        from . import submissions
        return submissions.command(db, identity_data, body)
    if op in epc.OPERATIONS:
        return epc.command(db, identity_data, body)
    if op in ("saveView", "views", "openView", "exportView", "shareView", "checkShare", "brief", "viewSource"):
        from .reports import command as report_command
        return report_command(db, identity_data, body)
    if op in ("receiveAudit", "receiveMonth", "approveAudit", "publishAudit", "auditReceipt", "monthReceipt"):
        from . import audit_delivery
        try:
            return audit_delivery.command(db, identity_data, body)
        except (OSError, KeyError, TypeError, AttributeError, IndexError, ValueError) as exc:
            raise Forbidden from exc
    if op in ("buildHistory", "compareBuilds", "applyBuild", "recordFailure", "rollbackBuild"):
        from . import training_builds
        return training_builds.command(db, identity_data, body)
    if op in ("riskHistory", "escalate", "allocate", "closeRisk", "reopenRisk"):
        from .risk_tasks import command as risk_command
        return risk_command(db, identity_data, body)
    if op in ("supply", "notify", "request", "inbox", "supplyReply", "supplyFile", "supplyReview",
              "supplyThread", "moduleAvailability"):
        from .supply_workflow import dispatch_extended
        return dispatch_extended(db, identity_data, body)
    if op in ("edit", "review", "prepare", "technical_decision", "approve", "accept", "decisions"):
        return decide(db, actor, generation, body)
    if op in ("resources", "diagnostics"):
        allowed(body.keys() == {"project", "generation", "action"})
        permitted = grants(db, actor, generation, body.get("project"), "diagnose" if op == "diagnostics" else "card")
        result = {"rows": list(project_rows(db, permitted))}
        if op == "resources":
            try:
                grants(db, actor, generation, body["project"], "suggest")
            except Forbidden:
                result["canSuggest"] = False
            else:
                result["canSuggest"] = True
        if role in ("R05", "R08"):
            result["risks"] = [ref for ref, in db.execute("""SELECT DISTINCT g.ref FROM permissions g
                JOIN proposals p ON p.id=g.proposal WHERE p.person=? AND p.generation=? AND p.project=?
                AND p.state='active' AND g.action='escalate'""", (actor, generation, body["project"])) if ref in permitted]
        if role == "R05":
            from . import risk_tasks
            direct = set(result.get("risks", []))
            result["riskLinks"] = [item for item in risk_tasks.issue_links(
                db, (actor, generation, role), body["project"], result["rows"]) if item["risk"] not in direct]
        return result
    if op not in ("read", "diagnose"):
        from .projections import query
        return query(db, actor, generation, body)
    allowed(body.keys() <= {"action", "generation", "project", "ref", "fields"})
    permitted = grants(db, actor, generation, body.get("project"), op, body.get("ref"), body.get("fields"))
    allowed(op in ("card", "link", "diagnose", "read") and exact(body.get("ref")))
    return {"rows": list(project_rows(db, permitted))}



def identifier(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", value))


ROUTES = {
    "document": (("R01", "edit", "submitted"), ("R02", "review", "reviewed")),
    "submission": (("R03", "prepare", "prepared"), ("R06", "technical_decision", "reviewed"),
                   ("R05", "approve", "issued"), ("R14", "accept", "accepted")),
}


def decide(db, actor, generation, body):
    """Record independent exchange decisions, never change the originating module's verdict."""
    op, project, ref = body["action"], body.get("project"), body.get("ref")
    allowed(exact(ref))
    history = op == "decisions"
    permission = grants(db, actor, generation, project, "history" if history else op,
                        ref, ["caseId", "route", "revision"])
    spec = db.execute("SELECT spec FROM proposals WHERE id=?", (permission[ref][1],)).fetchone()[0]
    role = json.loads(spec)["role"]
    fields = next(project_rows(db, permission))["fields"]
    route = fields["route"]
    allowed(identifier(fields["caseId"]) and route in ROUTES)
    scope = json.loads(db.execute("SELECT label FROM resources WHERE ref=?", (ref,)).fetchone()[0])
    case = digest([project, scope["contract"], scope["discipline"], scope["module"],
                   scope["package"], route, fields["caseId"], scope["revision"]])
    events = [json.loads(r[0]) for r in db.execute(
        "SELECT data FROM decisions WHERE case_id=? ORDER BY step", (case,))]
    if history:
        return {"events": events}
    allowed(body.keys() == {"project", "generation", "action", "ref", "reason", "step"})
    allowed(exact(body["reason"]) and type(body["step"]) is int)
    step = body["step"]
    if 0 <= step < len(events):
        previous = events[step]
        if all(previous[k] == v for k, v in dict(actor=actor, action=op, reason=body["reason"], ref=ref).items()):
            return previous
        raise Conflict("revision_conflict")
    allowed(step == len(events) and step < len(ROUTES[route]))
    duty, action, new = ROUTES[route][step]
    allowed(role == duty and action == op and not any(e["actor"] == actor for e in events))
    event = dict(actor=actor, role=role, action=op, ref=ref, reason=body["reason"], at=stamp(),
                 revision=scope["revision"], before=events[-1]["after"] if events else "draft", after=new)
    db.execute("INSERT INTO decisions VALUES(?,?,?)", (case, step, encode(event)))
    return event
