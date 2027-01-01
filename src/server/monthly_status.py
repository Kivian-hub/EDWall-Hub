"""Check only the Hub monthly route, event chain and manifest. Do not import the archives."""
import json
import re

from .assignments import allowed
from .assignment_inventory import digest, encode, stamp
from .audit_package import read_file, checksum


def verify(root, receipt):
    pin, info = receipt["monthPin"], receipt["result"]
    project = info["project"]
    allowed(re.fullmatch("[a-f0-9]{64}", pin))
    folder = root / pin
    allowed(folder.resolve() == folder and {v.name for v in folder.iterdir()} == {
        "monthly.json", "events.json", "SHA256SUMS.txt"})
    raw = read_file(folder / "SHA256SUMS.txt", 8192)
    allowed(checksum(raw) == pin)
    entries = raw.decode("utf-8-sig").splitlines()
    hashes = {name: h for h, name in (v.split("  ") for v in entries)}
    allowed(len(entries) == len(hashes))
    raw = read_file(folder / "monthly.json")
    log = read_file(folder / "events.json")
    allowed(checksum(raw) == hashes["monthly.json"] and checksum(log) == hashes["events.json"])
    route, history = json.loads(raw), json.loads(log)
    order = ("receiveRegisters", "checkRegisters", "issueRegisters", "presentA", "inspectA", "decideA",
             "presentB", "inspectB", "decideB", "routeMonth")
    allowed(len(history) == len(order) and history[-1] == route)
    subject = route["request"]["subject"]
    allowed(subject["project"] == project and subject["training"] is True and subject["profile"] == "monthly")
    parent = info["release"]
    for i, (action, event) in enumerate(zip(order, history)):
        actor = project + ("-R14" if action.startswith(("inspect", "decide")) else "-R13")
        allowed(event["action"] == action == event["request"]["action"] and event["actor"] == actor
                and event["request"]["subject"] == subject and event["previous"] == digest(history[:i])
                and event["training"] is True and event["productionApproval"] is False
                and event["proof"]["previousEvent"] == parent)
        parent = event["id"]
    proof = route["proof"]
    allowed(proof["recipient"] == "Hub" and proof["project"] == project and proof["training"] is True
            and proof["externalTransmission"] is False and proof["productionApproval"] is False)
    reg = proof["registry"]
    allowed(all(history[2]["proof"][k] == v for k, v in reg.items()) and history[2]["proof"]["status"] == "issued"
            and reg["source"] == info["pins"]["registryPin"] and reg["modelSha256"] == info["pins"]["ifcPin"]
            and reg["reviewSha256"] == info["reviewHash"] and reg["reviewed"] == info["reviewed"]
            and reg["release"] == info["release"] and reg["counts"] == info["registries"]
            and reg["zipSha256"] == hashes["registry.zip"] and reg["csvSha256"] == hashes["register.csv"])
    allowed(len(proof["decisions"]) == 2)
    result = {}
    for side, i, decision in zip(("A", "B"), (5, 8), proof["decisions"]):
        package = info["deliveries"][side]
        event = history[i]
        allowed(decision == dict(event["proof"], actor=event["actor"], id=event["id"], at=event["at"])
                and decision["actor"] == project + "-R14" and decision["status"] == "accepted"
                and decision["fullRecheck"] is True and decision["productionApproval"] is False
                and decision["recipient"] == project + "-R13" and decision["package"] == package["package"]
                and decision["archiveSha256"] == hashes[package["package"] + ".zip"]
                and decision["scopeSha256"] == info["pins"]["pin" + side]
                and decision["hashes"] == package["hashes"] and decision["counts"] == package["counts"]
                and decision["approval"]["id"] == package["release"]
                and [v["id"] for v in decision["sourceEvents"]] == package["events"])
        result[side] = {k: decision[k] for k in ("actor", "at", "id", "status", "package", "scopeSha256", "checkedFields")}
        changes = decision["changes"]
        allowed(len(changes) == len({c["id"] for c in changes}))
        for c in changes:
            allowed(c["author"] == project + "-R11-" + side and c["reviewer"] == project + "-R03"
                    and c["answer"] != c["recheck"] and c["before"] != c["sha256"]
                    and c["sha256"] == package["hashes"][c["table"] + ".csv"])
        result[side]["corrections"] = len(changes)
        result[side]["route"] = route["id"]
        result[side]["registry"] = history[2]["id"]
    return result


def receive(db, root, scope, user, epoch, ref, receipt, prior):
    decisions = verify(root, receipt)
    if prior:
        allowed(prior["actor"] == user and prior["ref"] == ref and prior["decisions"] == decisions)
        return prior
    status = dict(parent=receipt["id"], decisions=decisions, actor=user, at=stamp(), epoch=epoch,
                  ref=ref, manifest=receipt["monthPin"])
    status["id"] = digest(status)
    db.execute("INSERT INTO monthly_statuses VALUES(?,?,?,?)", (*scope, encode(status)))
    return status
