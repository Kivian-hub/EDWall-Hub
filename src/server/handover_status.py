"""Receive a pinned training handoff under current named project permissions."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from .assignment_inventory import digest, encode, stamp
from .assignments import allowed, grants, identifier, project_rows

SCHEMA = """
CREATE TABLE IF NOT EXISTS scoped_handoffs(
 project TEXT, release TEXT, edition TEXT, manifest TEXT, issuer TEXT, epoch INTEGER,
 ref TEXT, receipt TEXT, PRIMARY KEY(project,release,edition,issuer,epoch));
CREATE TABLE IF NOT EXISTS handoff_positions(
 receipt TEXT, project TEXT, line TEXT, tag TEXT, equipment TEXT, serial TEXT, edition TEXT, effective TEXT,
 PRIMARY KEY(receipt,line));
"""
FILES = {"E20.json", "E21.json", "E30.json", "received.json", "technical.json", "handoff.json"}


def read_status(root, pin, project, local, edition, *, positions=None):
    """Check exact file bytes and both independent E21/E30 pairs. There is no source archive."""
    allowed(isinstance(pin, str) and re.fullmatch("[0-9a-f]{64}", pin))
    path = root / "inbox" / pin
    allowed(path.resolve() == path)
    entries = list(path.iterdir())
    allowed({p.name for p in entries} == FILES | {"SHA256SUMS.txt"})
    allowed(all(p.resolve() == p and p.is_file() and 0 < p.stat().st_size <= 2_097_152 for p in entries))
    raw = (path / "SHA256SUMS.txt").read_bytes()
    allowed(sha256(raw).hexdigest() == pin)
    items = [v.split("  ") for v in raw.decode("utf-8-sig").splitlines()]
    files = {name: checksum for checksum, name in items}
    allowed(len(items) == len(FILES) and files.keys() == FILES)
    payload = {}
    for name in FILES:
        data = (path / name).read_bytes()
        allowed(sha256(data).hexdigest() == files[name])
        payload[name] = json.loads(data)
    route, release = payload["handoff.json"], payload["E20.json"]
    evidence = route["evidence"]
    issuer, recipient = project + "-R13", project + "-R14"
    allowed(route["action"] == route["input"]["action"] == "routeHub" and route["role"] == "R13"
            and route["actor"] == issuer and evidence["audience"] == [issuer, recipient]
            and evidence["status"] == "prepared" and evidence["recipient"] == "Hub"
            and evidence["training"] is True and evidence["externalTransmission"] is False
            and evidence["operationalAcceptance"] is False
            and evidence["files"] == {k: v for k, v in files.items() if k != "handoff.json"})
    subject = route["input"]["subject"]
    allowed(subject["project"] == project and subject["training"] is True and subject["edition"] == edition
            and release["scope"] == dict(subject, fullProject=False)
            and release["purpose"] == "E20" and release["recipientId"] == recipient
            and release["baselineId"] == subject["scopeSha256"]
            and release["baselineRevision"] == release["releaseRevision"] == edition
            and not release["exceptions"] and identifier(release["releaseId"]))
    package = release["packageSha256"]
    allowed(digest({k: v for k, v in release.items() if k != "packageSha256"}) == package)
    rows = release["items"]
    allowed(len(rows) == len(local) == subject["count"] and len(local) > 0)
    allowed(len({v["rowId"] for v in rows}) == len(rows))
    for row in rows:
        allowed(row["rowId"] in local and row["rowId"].startswith(project + "-"))
        allowed(local[row["rowId"]] == (row["tag"], row["tagId"], row["eq"], row["globalId"]))
        if positions is not None:
            allowed(identifier(row["serial"]))
            positions.append((row["rowId"], row["tag"], row["eq"], row["serial"]))
    times = []
    for decision, status, outcome, state in (("technical.json", "received.json", "receipt_only", "received"),
                                              ("E21.json", "E30.json", "accepted", "accepted")):
        d, s = payload[decision], payload[status]
        allowed(d["purpose"] == "E21" and d["outcome"] == outcome and d["packageSha256"] == package
                and d["actorId"] == s["recipientId"] == recipient and s["purpose"] == "E30"
                and s["sourceSha256"] == files[decision] and s["status"] == state
                and s["transferId"] == s["releaseId"] == d["subjectId"] == release["releaseId"]
                and s["baselineId"] == release["baselineId"] and d["recordedAt"] == s["recordedAt"])
        times.append(datetime.fromisoformat(d["recordedAt"]))
    allowed(times[0] < times[1] <= datetime.fromisoformat(route["at"]))
    return dict(project=project, manifest=pin, edition=edition, release=release["releaseId"], rows=len(rows),
                event=route["id"], packageSha256=package, source=issuer, recipient=recipient,
                delivery=payload["received.json"], decision=payload["E30.json"], training=True,
                operationalAcceptance=False, files=files)


def command(db, identity, body):
    actor, epoch, role = identity
    allowed(role in ("R13", "R14") and body.keys() == {"project", "generation", "action", "ref"})
    project, ref = body["project"], body["ref"]
    allowed(identifier(ref))
    action = "check_completeness" if role == "R13" else "read"
    rights = grants(db, actor, epoch, project, action, ref,
                    ["source", "manifest", "revision", "participant", "release"])
    fields = next(project_rows(db, rights))["fields"]
    allowed(fields["source"] == "Handover / Status" and fields["participant"] == project + "-" + role)
    pin, edition, release = fields["manifest"], fields["revision"], fields["release"]
    prior = db.execute("""SELECT h.receipt FROM scoped_handoffs h JOIN principals p
        ON h.issuer=p.person AND h.epoch=p.generation
        WHERE h.project=? AND h.release=? AND h.edition=? AND h.manifest=?
        AND EXISTS (SELECT 1 FROM proposals a JOIN permissions g ON a.id=g.proposal
                   WHERE a.project=h.project AND a.generation=h.epoch AND a.person=h.issuer
                   AND a.state='active' AND g.ref=h.ref AND g.action='check_completeness')""",
                       (project, release, edition, pin)).fetchone()
    if body["action"] == "handoverStatus":
        allowed(prior)
        return json.loads(prior[0])
    allowed(role == "R13")
    visible = grants(db, actor, epoch, project, "card")
    rows = [r["fields"] for r in project_rows(db, visible) if r["fields"].get("source") == "Supply / Transfer"]
    local = {v["id"]: (v["tag"], v["sourceId"], v["equipment"], v["guid"]) for v in rows
             if {"id", "tag", "sourceId", "equipment", "guid"} <= v.keys()}
    allowed(len(rows) == len(local))
    root = Path(db.execute("PRAGMA database_list").fetchone()[2]).resolve().parent
    try:
        positions = []
        status = read_status(root, pin, project, local, edition, positions=positions)
    except (KeyError, TypeError, AttributeError, OSError, IndexError) as error:
        raise ValueError("Cannot verify handoff") from error
    allowed(status["release"] == release)
    if prior:
        record = json.loads(prior[0])
        allowed(record["status"] == status and record["actor"] == actor and record["ref"] == ref)
        store_positions(db, record, positions)
        return record
    allowed(not db.execute("SELECT 1 FROM scoped_handoffs WHERE project=? AND release=? AND edition=? AND manifest<>?",
                           (project, release, edition, pin)).fetchone())
    receipt = dict(status=status, actor=actor, ref=ref, epoch=epoch, at=stamp())
    receipt["id"] = digest(receipt)
    db.execute("INSERT INTO scoped_handoffs VALUES(?,?,?,?,?,?,?,?)",
               (project, release, edition, pin, actor, epoch, ref, encode(receipt)))
    store_positions(db, receipt, positions)
    return receipt


def store_positions(db, receipt, positions):
    status = receipt["status"]
    db.executemany("INSERT OR IGNORE INTO handoff_positions VALUES(?,?,?,?,?,?,?,?)",
                   ((receipt["id"], status["project"], *v, status["edition"],
                     status["decision"]["recordedAt"][:10]) for v in positions))


def current(db, ref, values, cutoff):
    """Only reconcile an already granted serial. Never expose the E20 list or imply a newer PDF."""
    row = db.execute("""SELECT v.serial,v.edition,v.effective FROM resources r
        JOIN handoff_positions v ON r.project=v.project AND json_extract(r.label,'$.object_id')=v.line
        JOIN attributes a ON a.ref=r.ref AND a.field='source'
          AND json_extract(a.value,'$') IN ('Supply / Deliveries','Supply / V01')
        JOIN attributes b ON b.ref=r.ref AND b.field='tag' AND json_extract(b.value,'$')=v.tag
        JOIN attributes c ON c.ref=r.ref AND c.field='equipment' AND json_extract(c.value,'$')=v.equipment
        JOIN attributes d ON d.ref=r.ref AND d.field='serial' AND json_extract(d.value,'$')=v.serial
        JOIN scoped_handoffs h ON h.project=v.project AND json_extract(h.receipt,'$.id')=v.receipt
        JOIN principals p ON p.person=h.issuer AND p.generation=h.epoch
        JOIN proposals t ON t.person=h.issuer AND t.generation=p.generation AND t.project=r.project AND t.state='active'
        JOIN permissions g ON g.proposal=t.id AND g.ref=h.ref AND g.action='check_completeness'
        WHERE r.ref=? AND (? IS NULL OR v.effective<=?) ORDER BY v.effective DESC,v.edition DESC LIMIT 1""",
                     (ref, cutoff, cutoff)).fetchone()
    if row:
        serial, edition, when = row
        if "currentSerial" in values:
            values["currentSerial"] = serial
        if "editions" in values and "currentSerial" in values:
            values["editions"] = (values["editions"] + " | " if values["editions"] else "") + (
                f"E20 / E30 · {edition} · {when} · {serial}")
