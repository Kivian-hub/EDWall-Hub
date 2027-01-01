"""Pinned PDF pages, schedule rows and separately authorized complete documents."""
import hashlib
import json
import re

from .assignment_inventory import require
from .assignments import allowed, grants, identifier, project_rows


def stage(db, record, directory):
    links = json.loads(record["fields"]["sourceFiles"])
    require(directory and type(links) is list and 0 < len(links) <= 10)
    for item in links:
        require(set(item) == {"name", "page", "sha256", "original", "mode", "revision", "category"})
        require(all(isinstance(item[k], str) and re.fullmatch("[a-f0-9]{64}", item[k]) for k in ("sha256", "original")))
        require(identifier(item["name"]) and item["name"].endswith(".pdf") and identifier(item["revision"]))
        require(type(item["page"]) is int and item["page"] > 0)
        require(item["mode"] in ("sheet", "row", "original"))
        require((item["mode"] == "original") == (item["sha256"] == item["original"]))
        require(item["category"] in ("MP4368", "MP2111", "PID", "control", "passport", "EA4308", "MP4338"))
        pin = item["sha256"]
        path = directory / (pin + ".pdf")
        require(path.resolve().parent == directory.resolve() and 0 < path.stat().st_size <= 8388608)
        raw = path.read_bytes()
        require(raw.startswith(b"%PDF-") and hashlib.sha256(raw).hexdigest() == pin)
        db.execute("INSERT OR IGNORE INTO previews VALUES(?,?)", (pin, raw))


def command(db, identity, body):
    actor, generation, role = identity
    allowed(role in ("R01", "R02", "R09", "R10") and body.keys() == {"action", "generation", "project", "ref", "sha256"})
    project, ref, pin = body["project"], body["ref"], body["sha256"]
    allowed(identifier(ref) and isinstance(pin, str) and re.fullmatch("[a-f0-9]{64}", pin))
    rights = grants(db, actor, generation, project, "attachment", ref, ["sourceFiles"])
    for action in ("card", "link"):
        allowed(grants(db, actor, generation, project, action, ref, ["sourceFiles"]) == rights)
    fields = next(project_rows(db, rights))["fields"]
    allowed(any(v["sha256"] == pin for v in json.loads(fields["sourceFiles"])))
    row = db.execute("SELECT data FROM previews WHERE checksum=?", (pin,)).fetchone()
    allowed(row and row[0].startswith(b"%PDF-") and hashlib.sha256(row[0]).hexdigest() == pin)
    return row[0]
