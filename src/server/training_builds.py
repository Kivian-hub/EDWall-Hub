"""Isolated build exercise. All transitions are bound to named, visible telemetry."""
import json
from .assignment_inventory import digest, encode, exact, stamp
from .assignments import allowed, grants, project_rows

SCHEMA = """
CREATE TABLE IF NOT EXISTS training_stands(
 project TEXT, person TEXT, epoch INTEGER, config TEXT, PRIMARY KEY(project,person,epoch));
CREATE TABLE IF NOT EXISTS training_snapshots(
 id TEXT PRIMARY KEY, project TEXT, person TEXT, epoch INTEGER, config TEXT, checksum TEXT);
CREATE TABLE IF NOT EXISTS training_builds(
 project TEXT, person TEXT, epoch INTEGER, seq INTEGER, event TEXT,
 PRIMARY KEY(project,person,epoch,seq));
"""
STEPS = ("compareBuilds", "applyBuild", "recordFailure", "rollbackBuild")


def telemetry(db, person, epoch, project):
    permitted = grants(db, person, epoch, project, "diagnose")
    observations = {}
    for row in project_rows(db, permitted):
        raw = row["fields"]["event"]
        if not raw.startswith("Health {"):
            continue
        item = json.loads(raw[7:])
        exchange = item["exchange"]
        allowed(exchange.startswith(project + "-") and exchange not in observations)
        observations[exchange] = item
    summary, failures = {}, []
    for build in ("Build-A", "Build-B"):
        sample = [x for x in observations.values() if x["version"] == build]
        allowed(sample)
        errors = [x["exchange"] for x in sample if x["sync"] in ("Ошибка", "Failure")]
        summary[build] = dict(observations=len(sample), failed=len(errors),
                              downtime=sum(x["downtime"] for x in sample),
                              meanMs=round(sum(x["milliseconds"] for x in sample) / len(sample), 2))
        if build == "Build-B":
            failures = sorted(errors)
    allowed(failures)
    return digest(observations), summary, failures, observations


def configuration(project, observations, build):
    latest = {}
    for key, row in sorted(observations.items(), key=lambda v: v[1]["date"]):
        if row["version"] == build:
            latest[row["service"]] = key
    return dict(project=project, build=build, training=True, services=latest)


def readback(db, scope):
    row = db.execute("SELECT config FROM training_stands WHERE project=? AND person=? AND epoch=?", scope).fetchone()
    return json.loads(row[0]) if row else None


def command(db, identity, body):
    person, epoch, role = identity
    allowed(role == "R17")
    project, action = body["project"], body["action"]
    pin, summary, failures, observations = telemetry(db, person, epoch, project)
    scope = project, person, epoch
    events = [json.loads(row[0]) for row in db.execute(
        "SELECT event FROM training_builds WHERE project=? AND person=? AND epoch=? ORDER BY seq", scope)]
    allowed(all(e["source"] == pin for e in events))
    base = {"project", "generation", "action"}
    last = events[-1] if events else None
    config = readback(db, scope)
    if not last:
        allowed(config is None)
        config = configuration(project, observations, "Build-A")
    else:
        allowed(config and digest(config) == last["verified"] and config["build"] == last["build"])
    before = config["build"]
    if action == "buildHistory":
        allowed(body.keys() == base)
        return dict(training=True, project=project, build=before, summary=summary, events=events, config=config, verified=digest(config),
                    next=STEPS[len(events) % len(STEPS)], failures=failures, source=pin)
    allowed(body.keys() == base | {"parent", "reason", "source"} | ({"exchange"} if action == "recordFailure" else set()))
    allowed(exact(body["reason"]) and body["source"] == pin and action in STEPS)
    key = digest([scope, body])
    if last and key == last["id"]:
        return last
    allowed(action == STEPS[len(events) % len(STEPS)] and body["parent"] == (last["id"] if last else pin))
    after = {"applyBuild": "Build-B", "rollbackBuild": "Build-A"}.get(action, before)
    account = db.execute("SELECT name FROM principals WHERE person=?", (person,)).fetchone()[0]
    event = dict(id=key, project=project, actor=account, training=True, at=stamp(), action=action,
                 parent=body["parent"], before=before, build=after, reason=body["reason"], source=pin)
    if action == "compareBuilds":
        allowed(before == "Build-A")
        event.update(comparison=summary, snapshot=key, snapshotHash=digest(config))
        db.execute("INSERT INTO training_snapshots VALUES(?,?,?,?,?,?)", (key, *scope, encode(config), digest(config)))
    else:
        event.update(snapshot=last["snapshot"], snapshotHash=last["snapshotHash"])
        row = db.execute("""SELECT config,checksum FROM training_snapshots
             WHERE id=? AND project=? AND person=? AND epoch=?""", (event["snapshot"], *scope)).fetchone()
        allowed(row and event["snapshotHash"] == row[1] == digest(json.loads(row[0])))
        if action == "applyBuild":
            allowed(before == "Build-A" and digest(config) == row[1])
            config = configuration(project, observations, "Build-B")
        if action == "rollbackBuild":
            allowed(before == "Build-B" and last.get("failure"))
            config = json.loads(row[0])
            allowed(config["project"] == project and config["build"] == "Build-A")
    if action == "recordFailure":
        allowed(before == "Build-B" and body["exchange"] in failures)
        source = observations[body["exchange"]]
        event["failure"] = {k: source[k] for k in ("exchange", "version", "date", "service", "sync")}
    db.execute("INSERT OR REPLACE INTO training_stands VALUES(?,?,?,?)", (*scope, encode(config)))
    actual = readback(db, scope)
    allowed(actual == config and actual["build"] == after)
    event["verified"] = digest(actual)
    db.execute("INSERT INTO training_builds VALUES(?,?,?,?,?)", (*scope, len(events), encode(event)))
    return event
