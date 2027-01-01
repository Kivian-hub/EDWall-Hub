"""Strict reader for the local Audit training handoff and a separately pinned E10 profile."""
import base64
import csv
import io
import json
from hashlib import sha256
from datetime import date
import re

from .assignments import allowed, identifier
from .assignment_inventory import digest

REGISTERS = {"Tags", "Equipment", "TagProps", "EqProps", "DocTag", "TagTag", "DocDoc"}
REGISTRY = {"Documents", "Tags", "Equipment", "Links", "History/Snapshots", "History/IssueState"}
PINS = ("registryPin", "pinA", "pinB", "ifcPin", "modelPin")
CHAIN = [("R11", "submit", "submitted"), ("R06", "technical", "substantiated"),
         ("R03", "reconcile", "prepared"), ("R02", "review", "verified"),
         ("R05", "approve", "approved"), ("R05", "release", "issued")]


def checksum(data):
    return sha256(data).hexdigest()


def read_file(path, limit=33554432):
    allowed(path.resolve(strict=True) == path and path.is_file() and 0 < path.stat().st_size <= limit)
    return path.read_bytes()


def unpack(root, pin, registry):
    folder = root / pin
    tables = REGISTRY if registry else REGISTERS
    expected = {t + ".csv" for t in tables} | {"decisions.json", "R05.json"}
    if registry:
        expected |= {"manifest.json", "review.json", "proof.json"}
    raw = read_file(folder / "SHA256SUMS.txt", 8192)
    allowed(checksum(raw) == pin)
    entries = raw.decode("utf-8-sig").splitlines()
    files = {name: h for h, name in (line.split("  ") for line in entries)}
    allowed(len(entries) == len(expected) and files.keys() == expected)
    allowed({f.name for f in folder.iterdir()} == {f.split("/")[0] for f in expected} | {"SHA256SUMS.txt"})
    if registry:
        allowed((folder / "History").resolve() == folder / "History")
        allowed({f.name for f in (folder / "History").iterdir()} == {"Snapshots.csv", "IssueState.csv"})
    data = {}
    for name, h in files.items():
        raw = read_file(folder / name)
        allowed(checksum(raw) == h)
        if name.endswith(".csv"):
            rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";", strict=True))
            allowed(rows and rows[0] and all(len(row) == len(rows[0]) for row in rows[1:]))
            data[name[:-4]] = rows[1:]
        else:
            data[name[:-5]] = json.loads(raw)
    return files, data


def check_chain(data, files, project, revision, side):
    d = data["decisions"]
    registry = side == "Registry"
    label = project + ("-Registry-" + revision if registry else "-DS-" + d["asOf"][:7].replace("-", "") + "-" + revision + "-" + side)
    inputs = {"03_Input/CSV/" + k: v for k, v in files.items() if k.endswith(".csv") and "/" not in k} if registry else {
        k: v for k, v in files.items() if k.endswith(".csv")}
    allowed(d["training"] is True and d["accepted"] is True and not d["issues"] and d["customerDecision"] is None
            and d["inputs"] == inputs and d["package"] == label and d["project"] == project
            and d["revision"] == revision and date.fromisoformat(d["asOf"]).isoformat() == d["asOf"])
    history = d["history"]
    route = CHAIN[2:] if registry else CHAIN
    allowed(len(history) == len(route) and history[-1] == data["R05"] and d["actor"] == history[-1]["actor"])
    origin = parent = history[0]["ref"]
    allowed(identifier(origin))
    for event, (role, action, state) in zip(history, route):
        actor = project + "-" + role + ("-" + side if role == "R11" else "")
        allowed(event["role"] == role and event["action"] == action and event["status"] == state
                and event["actor"] == actor and event["project"] == project and event["ref"] == origin
                and event["parent"] == parent and event["target"] == side and identifier(event["id"])
                and event["hashes"] == inputs and event["package"] == label)
        parent = event["id"]
    return origin


def verify_answers(data, files, project, origin):
    manifest = data["manifest"]
    allowed(manifest["schema"] == "edwall.audit.accepted-registry/1" and manifest["projectCode"] == project
            and manifest["complete"] is True and manifest["training"] is True and not manifest["excluded"]
            and manifest["files"] == data["decisions"]["inputs"]
            and manifest["counts"] == {k + ".csv": len(data[k]) for k in REGISTRY})
    events, findings, pairs = set(), set(), []
    reviews = data["review"]
    allowed(reviews and len(reviews) % 2 == 0)
    for answer, check in zip(reviews[::2], reviews[1::2]):
        allowed(answer["action"] == "answer" and answer["status"] == "answered"
                and check["action"] == "recheck" and check["status"] == "verified"
                and check["role"] in ("R02", "R03", "R04") and answer["role"] in ("R01", "R10", "R11", "R12")
                and answer["actor"] != check["actor"] and check["parent"] == answer["id"]
                and answer["items"] == check["items"] and check["target"] == answer["target"])
        for e in (answer, check):
            allowed(e["project"] == project and e["ref"] == origin and e["actor"].split("-")[:2] == [project, e["role"]]
                    and identifier(e["id"]) and e["id"] not in events and e["count"] == len(e["items"]) > 0)
            events.add(e["id"])
        for item in check["items"]:
            allowed(item["id"].startswith(project + "-") and item["id"] not in findings
                    and item["before"] != item["sha256"] == manifest["inputs"][item["source"]])
            findings.add(item["id"])
        pairs.append([answer["id"], check["id"], check["count"]])
    return dict(pairs=len(pairs), reviewed=len(findings), chain=digest(pairs), reviewHash=files["review.json"])


def index(rows, pos=0):
    lookup = {r[pos]: r for r in rows}
    allowed(len(lookup) == len(rows) > 0)
    return lookup


def check_ds(ds, side, tags, equipment):
    package = ds["decisions"]["package"]
    counts = {name: len(ds[name]) for name in REGISTERS}
    allowed(counts == ds["decisions"]["checks"]["counts"])
    for name in REGISTERS:
        allowed(all(r[:2] == [package, side] for r in ds[name]))
    for kind, props, lookup, width in (("Tags", "TagProps", tags, 10), ("Equipment", "EqProps", equipment, 7)):
        subset = index(ds[kind], 2)
        allowed(all(row[2:2+width] == lookup[key][:width] for key, row in subset.items()))
        actual = {(r[2], r[4]): r[7] for r in ds[props]}
        expected = {(key, "A" + str(i+1)): value for key in subset for i, value in enumerate(lookup[key][-8:])}
        allowed(actual == expected and len(actual) == len(ds[props]))
    return counts


def model(root, p, project, tags, equipment):
    profile = read_file(root / p["modelPin"] / "E10-profile.json")
    allowed(checksum(profile) == p["modelPin"])
    z = json.loads(profile)
    manifest = json.loads(base64.b64decode(z["manifest"], validate=True))
    allowed(z["kind"] == manifest["purpose"] == "E10" and manifest["producer"] == "edwall-3d"
            and manifest["kind"] == "model-facts" and manifest["completeness"] == "complete"
            and manifest["synthetic"] is True and manifest["projectId"] == project and manifest["revision"] == "V3"
            and z["files"].keys() == {"data/payload.json"})
    payload = base64.b64decode(z["files"]["data/payload.json"], validate=True)
    allowed(manifest["files"] == [dict(path="data/payload.json", bytes=len(payload), sha256=checksum(payload))])
    data = json.loads(payload)
    snap = data["snapshot"]
    allowed(snap["sourceSha256"] == p["ifcPin"] and data["modelRevision"] == snap["modelRevision"] == "V3"
            and snap["elementCount"] == len(data["objects"]) > 0)
    result = []
    for item in data["objects"]:
        a = item["attributes"]
        key = a["RecordId"]
        allowed(tags[key][1] == item["tag"] and equipment[key][1] == a["Equipment"]
                and tags[key][8:10] == [a["Module"], a["Discipline"]])
        result.append(dict(originalId=key, tag=item["tag"], guid=item["elementId"], equipment=a["Equipment"],
                           section=a["Discipline"], module=a["Module"], classId=a["ClassId"], code=a["Code"]))
    return result


def inspect(root, p, project):
    allowed(all(re.fullmatch("[a-f0-9]{64}", p[k]) for k in PINS))
    files, reg = unpack(root, p["registryPin"], True)
    origin = check_chain(reg, files, project, p["revision"], "Registry")
    summary = verify_answers(reg, files, project, origin)
    tags, equipment = index(reg["Tags"]), index(reg["Equipment"])
    allowed(all(k.startswith(project+"-") for k in tags) and equipment.keys() <= tags.keys())
    allowed(all(r[1] == project for r in reg["Links"]))
    snaps, issues = reg["History/Snapshots"], reg["History/IssueState"]
    cutoff = reg["decisions"]["asOf"]
    index(snaps, 1)
    index(issues, 1)
    allowed(all(r[0] == cutoff and r[2] == tags[r[1]][1] and r[13:21] == tags[r[1]][-8:]
                and 0 <= int(r[24]) <= int(r[23]) <= int(r[22]) <= int(r[21]) for r in snaps))
    allowed(all(r[0] == cutoff and r[2] in tags and r[1].startswith(project+"-") for r in issues))
    details = {}
    for side in ("A", "B"):
        hashes, ds = unpack(root, p["pin"+side], False)
        allowed(check_chain(ds, hashes, project, p["revision"], side) == origin and ds["decisions"]["asOf"] == cutoff)
        counts = check_ds(ds, side, tags, equipment)
        details[side] = dict(package=ds["decisions"]["package"], counts=counts, hashes=ds["decisions"]["inputs"],
                             release=ds["R05"]["id"], at=ds["R05"]["at"], approval=ds["decisions"]["history"][-2]["id"],
                             events=[event["id"] for event in ds["decisions"]["history"]])
    elements = model(root, p, project, tags, equipment)
    summary.update(project=project, asOf=cutoff, revision=p["revision"], origin=origin,
                   registries=reg["manifest"]["counts"], release=reg["R05"]["id"], customerDecision=None,
                   deliveries=details, elements=len(elements), pins={k: p[k] for k in PINS})
    return summary, snaps, issues, elements
