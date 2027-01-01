"""Receive a checked Audit revision. It never grants access or records customer acceptance."""
from collections import Counter, defaultdict
import json
from pathlib import Path

from .assignment_inventory import digest, encode, stamp
from .assignments import allowed, grants, identifier, identity, project_rows, stage
from .audit_package import PINS, inspect

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_approvals(
 project TEXT, cutoff TEXT, revision TEXT, approval TEXT, PRIMARY KEY(project,cutoff,revision));
CREATE TABLE IF NOT EXISTS monthly_statuses(
 project TEXT, cutoff TEXT, revision TEXT, status TEXT, PRIMARY KEY(project,cutoff,revision));
CREATE TABLE IF NOT EXISTS audit_deliveries(
 project TEXT, cutoff TEXT, revision TEXT, receipt TEXT, publication TEXT,
 PRIMARY KEY(project,cutoff,revision));
"""
DUTY = {"R03": "reconcile", "R05": "approve", "R13": "check_completeness"}
ROLES = ("R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R10", "R11")
TITLES = {
    "Quality": ("QUALITY", "Качество данных", "section", ["completeness", "validity"]),
    "History / Snapshots": ("DATA", "Проверенные позиции", "section", ["completeness", "validity"]),
    "Issues": ("ISSUES", "Результат повторной проверки", "section", ["openCount", "closedCount"]),
    "Approved quality": ("SUMMARY", "Сводка качества", "section", ["completeness", "validity"]),
    "Approved issues": ("RESULT", "Закрытие замечаний", "section", ["openCount", "closedCount"]),
    "Audit / DS": ("DS", "Выпуск DS по реестрам", "registry", ["confirmedCount"]),
    "E10 / Profile": ("E10", "Разрешённая выборка модели V3", "module", ["count"]),
}


def channels(db, user, role, project):
    person, epoch, primary = identity(db, user)
    allowed(primary == role)
    scope = grants(db, person, epoch, project, "card")
    channels = {}
    for row in project_rows(db, scope):
        f = row["fields"]
        source = f.get("source")
        if source not in (TITLES.keys() | {"DS tables", "DS quality", "DS", "IFC checks"}):
            continue
        label = json.loads(db.execute("SELECT label FROM resources WHERE ref=?", (row["ref"],)).fetchone()[0])
        key = (source, label["organization"] if source.startswith("DS") else f.get("originalId", f["id"]))
        if key not in channels or label["revision"] > channels[key]["revision"]:
            channels[key] = label
    return channels


def catalog(db, project, destinations, result, status):
    """Intersect each routed user with prior authorized identities. Issue fresh, read-only proposals."""
    info, snapshots, issues, elements = result
    date, revision = info["asOf"], info["revision"]
    records, proposals = [], []
    allowed(destinations.keys() == set(ROLES) and len(set(destinations.values())) == len(ROLES))
    for role in ROLES:
        user = destinations[role]
        visible = channels(db, user, role, project)
        rules, sources = [], set()

        def add(template, source, key, values, version=revision):
            allowed(template and template["project"] == project)
            object_id = role + "-" + digest([project, date, revision, source, key])[:32]
            scope = dict(template, revision=version, object_id=object_id,
                         status="approved" if role == "R08" else "issued")
            fields = dict(values, source=source, asOf=date, id=object_id, originalId=key,
                          revision=version, status=scope["status"])
            if source == "Audit / DS":
                scope["package"] = fields["package"]
            elif source != "E10 / Profile":
                fields["release"] = info["release"]
            records.append(dict(scope=scope, fields=fields))
            rules.append(dict(scope=scope, actions=["card", "snapshot", "export", "link", "filter", "search"],
                              fields=sorted(fields)))
            sources.add(source)

        if role in ("R01", "R05", "R06", "R07", "R10"):
            source = "History / Snapshots" if role == "R05" else "Quality"
            for r in snapshots:
                label = visible.get((source, r[1]))
                if label and label["organization"] == r[11] and label["module"] == r[9] and label["discipline"] == r[6]:
                    add(label, source, r[1], dict(tag=r[2], section=r[6], module=r[9], classId=r[4], rule=r[5],
                        applicable=int(r[21]), filled=int(r[22]), checked=int(r[23]), valid=int(r[24]),
                        missingCount=int(r[21])-int(r[22])))
        if role in ("R02", "R05", "R06"):
            for r in issues:
                label = visible.get(("Issues", r[1]))
                if label and label["discipline"] == r[6]:
                    add(label, "Issues", r[1], dict(owner=r[3], section=r[6], rule=r[8], priority=r[9],
                        due=r[10], state=r[11], age=int(r[12]), overdue=int(r[13]),
                        closedCount=int(r[11] == "Закрыто"), openCount=int(r[11] != "Закрыто")))
        if role == "R08":
            for source, rows in (("Approved quality", snapshots), ("Approved issues", issues)):
                totals = defaultdict(Counter)
                for r in rows:
                    group = (r[6], r[8] if source == "Approved quality" else r[4])
                    if source == "Approved quality":
                        totals[group].update(applicable=int(r[21]), filled=int(r[22]), checked=int(r[23]),
                                             valid=int(r[24]), tagCount=1)
                    else:
                        totals[group].update(openCount=int(r[11] != "Закрыто"), closedCount=int(r[11] == "Закрыто"),
                                             overdue=int(r[13]), criticalOpen=int(r[9] == "Критическое" and r[11] != "Закрыто"))
                for (section, unit), counts in totals.items():
                    template = next((v for (s, k), v in visible.items()
                                     if s == source and k[10:] == section + unit), None)
                    if template:
                        axis = "system" if source == "Approved quality" else "module"
                        add(template, source, date + section + unit, dict(counts, section=section, **{axis: unit}))
        if role in ("R03", "R05", "R08", "R11"):
            for side, package in info["deliveries"].items():
                label = visible.get(({"R03": "DS tables", "R11": "DS quality"}.get(role, "DS"), side))
                if not label:
                    continue
                for table, count in package["counts"].items():
                    values = dict(supplier=side, registry=table, confirmedCount=count, package=package["package"],
                                  release=package["release"], approval=package["approval"], issued=package["at"][:10],
                                  customerDecision=status["decisions"][side]["status"],
                                  decisionDate=status["decisions"][side]["at"][:10],
                                  customerEvent=status["decisions"][side]["id"])
                    if role in ("R03", "R05"):
                        values["manifest"] = package["hashes"][table + ".csv"]
                    add(label, "Audit / DS", package["package"] + "/" + table, values)
        if role == "R04":
            for item in elements:
                key = item["originalId"]
                template = visible.get(("IFC checks", key))
                if template and template["module"] == item["module"]:
                    add(template, "E10 / Profile", key, dict(item, manifest=info["pins"]["modelPin"]), "V3")
        allowed(rules)
        reports = []
        for source in sorted(sources):
            kind, title, axis, measures = TITLES[source]
            reports.append(dict(name=f"{role}-DEC-{kind} · {title} · {date} · {revision}",
                                kind="chart", query="", filters={"source": source, "asOf": date},
                                group=axis, measures=measures, date=date))
        proposals.append(dict(account=user, role=role, grants=rules, reports=reports))
    return dict(project=project, records=records, proposals=proposals, authorities=[])


def command(db, account, body):
    actor, epoch, role = account
    project, ref, action = body["project"], body["ref"], body["action"]
    allowed(role in DUTY and body.keys() == {"generation", "project", "ref", "action"} and identifier(ref))
    rights = grants(db, actor, epoch, project, DUTY[role], ref)
    f = next(project_rows(db, rights))["fields"]
    allowed(f["source"] == "Audit / Delivery" and f["participant"] == role)
    name = db.execute("SELECT name FROM principals WHERE person=?", (actor,)).fetchone()[0]
    scope = (project, f["asOf"], f["revision"])
    previous = db.execute("SELECT receipt,publication FROM audit_deliveries WHERE project=? AND cutoff=? AND revision=?",
                          scope).fetchone()
    root = Path(db.execute("PRAGMA database_list").fetchone()[2]).resolve().parent
    if previous:
        receipt = json.loads(previous[0])
        allowed(receipt["result"]["pins"] == {k: f[k] for k in PINS} and f["monthPin"] == receipt["monthPin"])
        person, generation, primary = identity(db, receipt["actor"])
        allowed(primary == "R03" and generation == receipt["epoch"])
        grants(db, person, generation, project, "reconcile", receipt["ref"])
    monthly = db.execute("SELECT status FROM monthly_statuses WHERE project=? AND cutoff=? AND revision=?", scope).fetchone()
    status = json.loads(monthly[0]) if monthly else None
    if status:
        user, version, duty = identity(db, status["actor"])
        allowed(duty == "R13" and version == status["epoch"])
        grants(db, user, version, project, "check_completeness", status["ref"])
    if action in ("receiveMonth", "monthReceipt"):
        from .monthly_status import receive
        allowed(previous and role == "R13")
        if action == "monthReceipt":
            allowed(status)
            return status
        return receive(db, root / "inbox", scope, name, epoch, ref, receipt, status)
    signed = db.execute("SELECT approval FROM audit_approvals WHERE project=? AND cutoff=? AND revision=?", scope).fetchone()
    approval = json.loads(signed[0]) if signed else None
    if action == "auditReceipt":
        allowed(role != "R13")
        allowed(previous)
        return dict(receipt=receipt, monthly=status, approval=approval, publication=json.loads(previous[1]) if previous[1] else None)
    allowed((action == "receiveAudit" and role == "R03") or
            (action in ("approveAudit", "publishAudit") and role == "R05" and previous and receipt["actor"] != name))
    result = inspect(root / "inbox", f, project)
    allowed(result[0]["asOf"] == f["asOf"])
    if previous:
        allowed(receipt["result"] == result[0])
    if action == "receiveAudit":
        if previous:
            allowed(receipt["actor"] == name and receipt["ref"] == ref)
            return receipt
        receipt = dict(actor=name, epoch=epoch, ref=ref, at=stamp(), result=result[0], monthPin=f["monthPin"])
        receipt["id"] = digest(receipt)
        db.execute("INSERT INTO audit_deliveries VALUES(?,?,?,?,NULL)", (*scope, encode(receipt)))
        return receipt
    allowed(status and status["parent"] == receipt["id"])
    if approval:
        allowed(approval["actor"] == name and approval["ref"] == ref and approval["epoch"] == epoch
                and approval["parent"] == status["id"])
    from .monthly_status import verify
    allowed(verify(root / "inbox", receipt) == status["decisions"])
    if action == "approveAudit":
        if approval:
            return approval
        approved = dict(actor=name, ref=ref, epoch=epoch, at=stamp(), parent=status["id"],
                        release=result[0]["release"], packages=[s["release"] for s in result[0]["deliveries"].values()])
        approved["id"] = digest(approved)
        db.execute("INSERT INTO audit_approvals VALUES(?,?,?,?)", (*scope, encode(approved)))
        return approved
    allowed(approval)
    if previous[1]:
        issued = json.loads(previous[1])
        allowed(issued["actor"] == name and issued["epoch"] == epoch and issued["ref"] == ref)
        return issued
    cat = catalog(db, project, json.loads(f["destinations"]), result, status)
    keys = stage(None, cat, _db=db)
    issued = dict(actor=name, ref=ref, epoch=epoch, at=stamp(), parent=approval["id"], monthly=status["id"], proposals=dict(zip(ROLES, keys)),
                  reports=sum(len(p["reports"]) for p in cat["proposals"]), records=len(cat["records"]))
    issued["id"] = digest(issued)
    db.execute("UPDATE audit_deliveries SET publication=? WHERE project=? AND cutoff=? AND revision=?",
               (encode(issued), *scope))
    return issued
