from server.assignment_inventory import require

"""Training workbook readers for properties."""
import collections
import datetime as dt
import hashlib
import json
import re

from .inputs import table


def span(a, b):
    return (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days


def verify(source):
    pr = source.pr
    data = source.data
    registry = source.registry
    b = source.root / "DS"
    model = source.models["V1"]
    norm = lambda v: re.sub("\\s+", "", v)
    index = collections.defaultdict(list)
    for date in ["2026-09-30", "2026-10-31", "2026-11-30"]:
        for registry, attr in [("TagProps", "EDWall_Properties"), ("EqProps", "EDWall_Equipment")]:
            for row in table(b / date / (registry + ".csv")):
                package, org, tid, name, code, field, label, value, doc, rev, page, decision = row
                expected = model[tid]
                slot = int(code[1:]) - 1
                domain = expected[attr]
                require(expected["tag" if registry == "TagProps" else "equipment"] == name and len(domain) == 8)
                reference = domain[slot][1]
                key = doc + "@" + rev + "/" + page
                result = "missing"
                pin = ""
                if value:
                    src = source.page(doc, page)
                    text = norm(src["text"])
                    pin = src["sha256"]
                    require(doc in text and name in text and (src["page"] == page))
                    if doc.endswith("-5101"):
                        require(norm(domain[slot][0] + reference) in text)
                    else:
                        anchor = name + (expected["module"] if registry == "TagProps" else "")
                        require(norm(anchor + "".join((v[1] for v in domain))) in text)
                    if src["revision"] != rev:
                        result = "superseded source"
                    elif reference != value:
                        result = "value differs"
                    else:
                        result = "verified"
                entry = dict(
                    date=date,
                    registry=registry,
                    project=pr,
                    package=package,
                    record=tid,
                    field=code,
                    source=key,
                    sha256=pin,
                    state=result,
                )
                if result not in ("missing", "verified"):
                    entry.update(actual=value, reference=reference)
                index[date, registry, package, tid].append(entry)
    for rec, roles in data:
        f = rec["fields"]
        if f.get("source") != "DS quality":
            continue
        evidence = index[f["asOf"], f["registry"], f["package"], f["originalId"]]
        require(len(evidence) == f["applicable"] == 8 and len({v["field"] for v in evidence}) == 8)
        require(sum((v["state"] != "missing" for v in evidence)) == f["checked"])
        f["valid"] = sum((v["state"] == "verified" for v in evidence))
        f["qualityBasis"] = "A1–A8 / " + f["registry"] + " / PDF + IFC V1 / " + f["package"]
        f["exceptionsByField"] = " | ".join(
            (v["field"] + " " + v["state"] for v in evidence if v["state"] != "verified")
        )
        f["sourceChecksums"] = " ".join(sorted({v["sha256"] for v in evidence if v["sha256"]}))
        f["id"] = rec["scope"]["object_id"] = (
            roles[0] + "-" + hashlib.sha256(json.dumps(f, sort_keys=True).encode()).hexdigest()[:32]
        )
