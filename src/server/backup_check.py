"""Named technical rehearsal, isolated from live configuration and business records."""
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile
import zlib

from .assignment_inventory import digest, encode, stamp
from .assignments import allowed, grants, identifier, project_rows

SCHEMA = """
CREATE TABLE IF NOT EXISTS backup_tests(
  id TEXT PRIMARY KEY, person TEXT, epoch INTEGER, ref TEXT, result TEXT);
"""


def verify(raw, expected, project):
    """Read just the fixed manifest and configuration. Never extract caller-controlled paths."""
    result = dict(sha256=hashlib.sha256(raw).hexdigest(), expected=expected, outcome="rejected")
    if not 0 < len(raw) <= 10000:
        return result
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sorted(z.namelist()) != ["Config.csv", "SHA256SUMS.txt"]:
                return result
            if any(item.file_size > 4096 or item.flag_bits & 1 or item.compress_type not in (
                    zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for item in z.infolist()):
                return result
            data = z.read("Config.csv")
            actual = hashlib.sha256(data).hexdigest()
            result["actual"] = actual
            if actual != expected or z.read("SHA256SUMS.txt").decode().split() != [expected, "Config.csv"]:
                return result
            rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";", strict=True))
            if len(rows) != 2 or len(rows[1]) != 4 or rows[1][0] != project or rows[1][3] != project+"-RESTORE-01":
                return result
            result.update(outcome="verified", control=rows[1][3], version=rows[1][1], data=data)
    except (ValueError, RuntimeError, zipfile.BadZipFile, zlib.error, EOFError, OSError, csv.Error):
        pass
    return result


def check_result(db, record):
    """Read immutable history with a current file check. Never trust the database alone."""
    if record.get("outcome") != "restored":
        return record
    try:
        root = Path(db.execute("PRAGMA database_list").fetchone()[2]).resolve().parent
        path = root / "restore-tests" / record["id"] / "Config.csv"
        if (path.resolve() == path and path.relative_to(root).as_posix() == record.get("file")
                and path.is_file() and path.stat().st_size <= 4096
                and hashlib.sha256(path.read_bytes()).hexdigest() == record["expected"] == record["actual"]):
            return record
    except (OSError, RuntimeError, ValueError):
        pass
    return dict(record, outcome="unavailable", recordedOutcome="restored")


def observed(db, proposal, event):
    """Only project the exact tested archive in the current named technical assignment."""
    if '"archiveSha256"' not in event:
        return event
    category, raw = event.split(" ", 1)
    item = json.loads(raw)
    tested = db.execute("""SELECT b.result FROM backup_tests b JOIN proposals p
        ON p.person=b.person AND p.generation=b.epoch
        WHERE p.id=? AND p.state='active' AND json_extract(b.result,'$.project')=p.project
        AND json_extract(b.result,'$.sha256')=? AND json_extract(b.result,'$.archive')=?
        ORDER BY b.rowid DESC LIMIT 1""", (proposal, item.get("archiveSha256"), item.get("archive"))).fetchone()
    if not tested:
        return event
    outcome = check_result(db, json.loads(tested[0]))
    for name in ("actual", "outcome", "version", "control", "at", "file"):
        if name in outcome:
            item[name] = outcome[name]
    return category + " " + encode(item)


def command(db, account, body):
    person, epoch, role = account
    project, ref = body.get("project"), body.get("ref")
    allowed(role == "R17" and identifier(project) and identifier(ref))
    rights = grants(db, person, epoch, project, "diagnose", ref, ["event"])
    raw_event = next(project_rows(db, rights))["fields"]["event"]
    allowed(raw_event.startswith("Restore {"))
    task = json.loads(raw_event.split(" ", 1)[1])
    allowed(task.get("stand") == "TEST-"+project and task.get("approval") and task.get("expected"))
    base = {"action", "project", "ref", "generation"}
    if body["action"] == "backupHistory":
        allowed(body.keys() == base)
        return {"tests": [check_result(db, json.loads(v[0])) for v in db.execute(
            "SELECT result FROM backup_tests WHERE person=? AND epoch=? AND ref=? ORDER BY rowid",
            (person, epoch, ref))]}
    allowed(body.keys() == base | {"name", "content"} and body["name"] == task["archive"]
            and isinstance(body["content"], str))
    raw = base64.b64decode(body["content"], validate=True)
    result = verify(raw, task["expected"], project)
    if task.get("archiveSha256") != result["sha256"]:
        result["outcome"] = "rejected"
    data = result.pop("data", None)
    key = digest([person, epoch, ref, result["sha256"]])
    prior = db.execute("""SELECT result FROM backup_tests
        WHERE person=? AND epoch=? AND ref=? AND json_extract(result,'$.sha256')=?
        ORDER BY rowid DESC LIMIT 1""", (person, epoch, ref, result["sha256"])).fetchone()
    if prior:
        current = check_result(db, json.loads(prior[0]))
        if current["outcome"] != "unavailable":
            return current
        allowed(result["outcome"] == "verified")
        result.update(previous=current["id"], reason="restore_file_unavailable")
        key = digest([key, current["id"], stamp()])
    result.update(id=key, project=project, archive=task["archive"], approval=task["approval"], at=stamp())
    if result["outcome"] == "verified":
        root = Path(db.execute("PRAGMA database_list").fetchone()[2]).resolve().parent
        folder = root / "restore-tests" / key
        allowed(folder.resolve().parent.parent == root and not folder.exists())
        folder.mkdir(parents=True, exist_ok=False)
        target = folder / "Config.csv"
        with target.open("xb") as stream:
            stream.write(data)
        allowed(target.read_bytes() == data)
        result.update(outcome="restored", file=target.relative_to(root).as_posix())
    db.execute("INSERT INTO backup_tests VALUES(?,?,?,?,?)", (key, person, epoch, ref, encode(result)))
    return result
