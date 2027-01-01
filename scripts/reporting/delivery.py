"""Read local exchanges pinned by the operator. Never infer a release from a planned date."""

import json
import re

from epc_source import compare_scans
from pypdf import PdfReader

from server.assignment_inventory import require

from .inputs import checked, sha, sheet


def index(folder, pin):
    file = checked(folder, "index.json")
    require(sha(file) == pin)
    config = json.loads(file.read_bytes())
    require(config["project"] == folder.name)
    names = {"templates.json", "V1.json", "V2.json", "month.json", "terms.json", "Base.json", "CR-02.json"}
    names.update({"snapshot.png", "image-events.json"})
    for rev in ("00", "01", "02"):
        names.update({"audit-" + rev + ".pdf", "control-" + rev + ".xlsx"})
    require(set(config["inputs"]) == names)
    for name, expected in config["inputs"].items():
        require(sha(checked(folder, name)) == expected)
    return config


def load(folder, name):
    return json.loads((folder / (name + ".json")).read_bytes())


def protocols(source, folder):
    source.protocols = {}
    source.findings = {}
    source.controls = []
    source.rules = set()
    for rev in ("00", "01", "02"):
        rows = sheet(folder / ("control-" + rev + ".xlsx"), "Ведомости")
        doc = rows[0][0]
        require(doc.startswith(source.pr + "-") and all(r[0] == doc and r[1] == rev for r in rows))
        file = folder / ("audit-" + rev + ".pdf")
        text = " ".join(" ".join(p.extract_text() for p in PdfReader(file).pages).split())
        require(
            text.startswith(doc + " ")
            and "Source revision · " + rev in text
            and "Checked · " + source.pr + "-R02 ·" in text
        )
        counts = re.search(r"Rows · (\d+) Rows with findings · (\d+) Findings · (\d+)", text)
        require(counts and int(counts[1]) == len(rows))
        pattern = r"/ (L\d+) / (\w+) / Control\.xlsx/Ведомости/(\d+) / ([\w, ]+?) /"
        found = {}
        for key, vendor, number, rules in re.findall(pattern, text):
            require(int(number) >= 2 and rows[int(number) - 2][4:6] == (key, vendor) and key not in found)
            found[key] = rules.split(", ")
            source.rules.update(found[key])
        require(len(found) == int(counts[2]) and sum(map(len, found.values())) == int(counts[3]))
        source.findings[rev] = found
        source.protocols[rev] = sha(file)
        source.controls.extend(rows)


def bind(source, folder):
    protocols(source, folder)
    image = folder / "snapshot.png"
    events = load(folder, "image-events")["events"]
    require(len(events) >= 4 and all(r["action"] == "open_snapshot" for r in events[3:]))
    require([r["action"] for r in events[:3]] == ["submit_snapshot", "preview_snapshot", "issue_snapshot"])
    require([r["actor"] for r in events[:3]] == [source.pr + "-" + v for v in ("R04", "R05", "R05")])
    for r in events[2:]:
        require(
            r["recipient"] == source.pr + "-R08"
            and r["status"] == "issued"
            and r["sha256"] == sha(image)
            and r["source"]["revision"] == "V3"
            and r["source"] == events[2]["source"]
            and (r["action"] == "issue_snapshot" or r["actor"] == r["recipient"])
        )
    source.preview = image
    for name, path in source.paths.items():
        scan = load(folder, name)
        require(scan["ref"]["sha256"] == sha(path) and scan["ref"]["revision"] == name)
    source.clashes = compare_scans(source.pr, *(load(folder, n)["checks"] for n in ("V1", "V2")))
    for entry in source.clashes:
        entry["events"] = {name: sha(folder / (name + ".json")) for name in source.paths}
    source.standards = {}
    for name in ("Base", "CR-02"):
        item = load(folder, name)
        require(item["purpose"] == "E02" and item["projectId"] == source.pr)
        source.standards[item["versions"][-1]["revision"]] = sha(folder / (name + ".json"))
    require(all(r[3] in source.standards for r in source.controls))


def exchanges(source, folder):
    p = source.pr
    route = load(folder, "month")
    require(
        route["actor"] == p + "-R13"
        and route["action"] == "routeMonth"
        and route["training"] is True
        and route["proof"]["project"] == p
        and not route["productionApproval"]
    )
    decisions = route["proof"]["decisions"]
    require({r["package"][-1] for r in decisions} == {"A", "B"} and len(decisions) == 2)
    for item in decisions:
        require(
            item["actor"] == p + "-R14"
            and item["approval"]["actor"] == p + "-R05"
            and item["fullRecheck"]
            and item["package"].startswith(p + "-DS-")
            and not item["productionApproval"]
        )
        for role in ("R05", "R13", "R14"):
            source.add(
                role,
                "Monthly handover",
                item["id"],
                item["at"][:10],
                dict(
                    decision=item["status"],
                    package=item["package"],
                    sha256=item["archiveSha256"],
                    reviewed=item["checkedFields"],
                    actor=item["actor"],
                    receipt=route["id"],
                ),
                package=item["package"],
                organization=item["package"][-1],
            )
    terms = load(folder, "terms")
    require(
        terms["actor"] == p + "-R16"
        and terms["recipient"] == p + "-R05"
        and terms["training"] is True
        and terms["project"] == p
        and terms["customerRelease"] is False
    )
    links = {(f["line"], f["code"]): f for f in terms["items"]}
    for entry in source.supply:
        f = entry["fields"]
        if f["source"] != "Supply / Obligations":
            continue
        actual = links.pop((f["line"], f["code"]))
        require(
            actual["projectId"] == p and actual["vendor"] == f["supplier"] and actual["contract"] == f["contract"]
        )
        for role in ("R05", "R16"):
            source.add(
                role,
                "Contract review",
                f["id"],
                None,
                dict(
                    line=f["line"],
                    code=f["code"],
                    due=actual["due"],
                    completed=actual["fulfilled"],
                    outstanding=int(actual["open"]),
                    sha256=actual["sha256"],
                ),
                organization=f["supplier"],
                package=f["package"],
                contract=f["contract"],
                revision=terms["revision"],
            )
    require(not links and len(terms["items"]) == len({(f["line"], f["code"]) for f in terms["items"]}))
    for record, roles in source.data:
        fields = record["fields"]
        if fields.get("source") == "Standard":
            fields["e02"] = source.standards[fields["revision"]]
