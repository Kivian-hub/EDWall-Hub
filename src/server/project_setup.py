"""Create a scoped training project from a locally staged PBS and assignment matrix."""
import json
import re

from .assignment_inventory import digest, encode, exact, require, stamp
from .assignments import allowed, authority, identifier

SCHEMA = """
CREATE TABLE IF NOT EXISTS project_plans(
 project TEXT PRIMARY KEY, plan TEXT NOT NULL, opening TEXT);
"""


def stage(db, catalog, keys):
    project = catalog["project"]
    modules = [v["fields"] for v in catalog["records"] if v["fields"].get("source") == "PBS"]
    require(modules and keys and identifier(project))
    hashes = {m["sha256"] for m in modules}
    require(len(hashes) == 1 and re.fullmatch("[0-9a-f]{64}", modules[0]["sha256"]))
    require(len({m["module"] for m in modules}) == len(modules))
    require(all(identifier(m["module"]) and exact(m["description"]) for m in modules))
    plan = dict(project=project, pbs=modules[0]["sha256"], matrix=digest(sorted(keys)),
                modules=sorted(m["module"] for m in modules), count=len(keys))
    db.execute("INSERT OR IGNORE INTO project_plans VALUES(?,?,NULL)", (project, encode(plan)))
    require(db.execute("SELECT plan FROM project_plans WHERE project=?", (project,)).fetchone() == (encode(plan),))


def plans(db, actor):
    result = []
    for raw, opened in db.execute("""SELECT plan,opening FROM project_plans p
        JOIN authorities a ON a.project=p.project WHERE a.person=? AND a.duty='R05'""", (actor,)):
        item = json.loads(raw)
        item["operators"] = [row[0] for row in db.execute("""SELECT name FROM principals p
            JOIN authorities a USING(person) WHERE a.duty='R17' AND a.project=? ORDER BY name""", (item["project"],))]
        item["opening"] = json.loads(opened) if opened else None
        result.append(item)
    return result


def create(db, identity, body):
    actor, epoch, role = identity
    allowed(role == "R05" and body.keys() == {"action", "project", "generation", "pbs", "matrix",
                                           "operator", "release", "exceptions"})
    project = body["project"]
    authority(db, project, actor, "R05")
    selected = next((item for item in plans(db, actor) if item["project"] == project), None)
    allowed(selected and body["operator"] in selected["operators"])
    allowed(all(body[k] == selected[k] for k in ("pbs", "matrix")))
    allowed(exact(body["release"]) and exact(body["exceptions"]))
    event = dict(body, actor=actor)
    if selected["opening"]:
        prior = selected["opening"]
        allowed(all(prior.get(k) == v for k, v in event.items()))
        return prior
    staged = sorted(k for k, in db.execute("SELECT id FROM proposals WHERE project=? AND state='pending'", (project,)))
    allowed(digest(staged) == body["matrix"])
    event["at"] = stamp()
    event["id"] = digest(event)
    db.execute("UPDATE project_plans SET opening=? WHERE project=?", (encode(event), project))
    return event
