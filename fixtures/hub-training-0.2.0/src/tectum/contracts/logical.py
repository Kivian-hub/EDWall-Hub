"""Logical records are keyed projections, never positional joins."""
import re
from collections import Counter
from .validation import DECIMAL, LOGICAL, MIB, digest, limit, parse, require, utc, validate

RECORDS = {
    "standard": ("Rule",),
    "delivery": ("Entity", "Fact", "Evidence"),
    "links": ("Evidence", "Edge"),
    "reconciliation": ("AuditProfile", "Allocation"),
    "findings": ("Case", "Observation", "Evidence"),
    "baseline": ("Edge", "Evidence"),
    "readiness": ("Condition",),
    "impact": ("Change", "FindingPath"),
}
TEXT = {"standard": ("nativeVersion", "nativeProfile", "publicationId"),
        "delivery": ("supplier", "discipline", "stage", "scopeId"),
        "links": ("modelRevision", "registryRevision")}


def attributes(data, demo):
    attrs, records = {}, {}
    parents = {"meta"}
    for table, rows in data.items():
        if isinstance(rows, list):
            require(len({r["id"] for r in rows}) == len(rows), table, "unique ids")
            parents.update(table + "/" + r["id"] for r in rows)
    for row in data["attributes"]:
        name, parent, kind, value = (row[k] for k in ("name", "parent", "type", "value"))
        key = parent, name
        require(parent in parents and key not in attrs, "attributes.parent", "unique and resolvable")
        attrs[key] = row
        if kind == "utc":
            utc(value, "attributes.utc")
        elif kind == "decimal":
            require(re.fullmatch(DECIMAL, value), "attributes.decimal")
        elif kind == "boolean":
            require(value in ("true", "false"), "attributes.boolean")
        elif kind == "ref":
            require(re.fullmatch(r"[0-9a-f]{64}|[^\s/]+/[^\s/]+/[^\s]+|[^\s:]+:[^\s]+", value),
                    "attributes.ref", "qualified reference")
        elif kind == "json":
            limit(len(value.encode()), 16 * MIB, "attributes.json")
            parsed = parse(value.encode())
        if name in LOGICAL:
            require(kind == "json" and (parent == "meta" or name == "Decision"
                    and parent.startswith("decisions/")), "attributes.logical")
            validate(parsed, LOGICAL[name], name)
            if parent != "meta":
                require(len(parsed) == 1 and parsed[0]["decisionId"] == parent.split("/", 1)[1], name)
            records.setdefault(name, []).extend(parsed)
    if not demo:
        for name in RECORDS[data["kind"]]:
            require(name in records, name, "required logical array")
        for name in TEXT.get(data["kind"], ()):
            require(attrs.get(("meta", name), {}).get("type") == "text", name, "text metadata")
        for r in data.get("conditions", []):
            for name in ("validUntil", "knownAt", "effectiveAt"):
                require(attrs.get(("conditions/" + r["id"], name), {}).get("type") == "utc", name)
        for r in data.get("cases", []):
            require(attrs.get(("cases/" + r["id"], "review_required"), {}).get("type") == "boolean",
                    "review_required")
    allowed = {*RECORDS[data["kind"]], "Decision", "Evidence"}
    require(records.keys() <= allowed, "attributes", "records for this kind")
    for name, rows in records.items():
        keys = LOGICAL[name]["items"]["required"][:1]
        if name in ("Observation", "Condition"):
            keys = LOGICAL[name]["items"]["required"][:2]
        if name not in ("FindingPath", "Allocation"):
            require(len(rows) == len({tuple(r[k] for k in keys) for r in rows}), name, "unique keys")
        if name in ("Entity", "Edge"):
            require(all(r["validTo"] is None or r["validFrom"] < r["validTo"] for r in rows), name)
    return attrs, records


def freeze(value):
    return tuple(value) if isinstance(value, list) else value


def project(rows, records, fields, name):
    def keys(entries, columns):
        return Counter(tuple(freeze(row[k]) for k in columns) for row in entries)
    require(keys(rows, fields.keys()) == keys(records, fields.values()), name, "exact keyed projection")


def projections(d, rec, files, parents):
    def match(table, name, fields):
        if name in rec or d.get(table) and name == "Decision":
            project(d.get(table, []), rec.get(name, []), fields, name)

    match("decisions", "Decision", dict(id="decisionId", subject="subjectRef", action="action",
          actor="actor", reason="reason", at="recordedAt", expires="expiresAt",
          version="expectedVersion", replaces="replaces"))
    match("rules", "Rule", dict(id="ruleId", severity="severity"))
    match("facts", "Fact", dict(id="factId", subject="entityId", field="propertyId",
          raw="raw", state="state", value="typedValue", unit="unit"))
    match("cases", "Case", dict(id="caseId", subject="subjectId", field="propertyId", rule="ruleId"))
    match("results", "Condition", dict(id="conditionId", work="packageRef", result="result"))
    match("changes", "Change", dict(id="changeId", subject="entityId", field="field", kind="kind"))
    match("paths", "FindingPath", dict(change="changeId", target="targetId", edges="edgeIds",
          evidence="evidenceRefs", revision="revision", cut="cutReason"))
    evidence = {r["evidenceId"]: r for r in rec.get("Evidence", [])}
    if "Rule" in rec:
        rules = {r["id"]: r for r in d["rules"]}
        for r in rec["Rule"]:
            base = rules[r["ruleId"]]
            applicability = r["applicability"]
            target = applicability.get("target") if isinstance(applicability, dict) else applicability
            require(target == base["target"], "Rule.target")
            evaluator = r["evaluator"]
            require(isinstance(evaluator, dict), "Rule.evaluator", "projected evaluator fields")
            for key in ("field", "relation", "argument", "unit", "supported"):
                require(type(evaluator.get(key)) is type(base[key]) and evaluator[key] == base[key],
                        "Rule." + key)
            if evidence:
                require(r["evidenceId"] in evidence, "Rule.evidenceId")
    if "Fact" in rec:
        require("Entity" in rec and "Evidence" in rec, "Fact.references")
        entities = {r["entityId"] for r in rec["Entity"]}
        sources = {r["id"]: digest(files[r["path"]]) for r in d["files"]}
        facts = {r["id"]: r for r in d["facts"]}
        for r in rec["Fact"]:
            f = facts[r["factId"]]
            e = evidence.get(r["evidenceId"])
            require(r["entityId"] in entities and e and e["fileHash"] == sources[f["source"]]
                    and e["locator"].split("#")[-1] == f["cell"], "Fact.evidenceId")
        tags = {r["entityId"]: r["rawTag"] for r in rec["Entity"]}
        for row in d["facts"]:
            if row["field"] == "tag":
                require(row["raw"] == tags[row["subject"]], "Entity.rawTag")
    if "Edge" in rec:
        require(all(r["evidenceId"] in evidence for r in rec["Edge"]), "Edge.evidence")
    if "Edge" in rec and d["kind"] == "baseline":
        match("edges", "Edge", dict(id="edgeId", src="fromId", dst="toId", relation="relation",
              fields="fields", state="state", start="validFrom", end="validTo"))
        compare_evidence(d["edges"], rec["Edge"], "edgeId", evidence)
    if "Edge" in rec and d["kind"] == "links":
        edges = {r["edgeId"]: r for r in rec["Edge"]}
        expected = {r["id"] for r in d["matches"] if r["state"] != "unmatched"}
        require(edges.keys() == expected.union(r["id"] for r in d["anchors"]), "Edge.ids")
        for row in d["matches"]:
            if row["state"] == "unmatched":
                continue
            edge = edges.get(row["id"])
            require(edge and edge["fromId"] == row["subject"] and edge["toId"] == row["object"]
                    and edge["state"] == row["state"], "Edge.match")
            compare_evidence([row], [edge], "edgeId", evidence)
        for row in d["anchors"]:
            edge = edges.get(row["id"])
            require(edge and edge["fromId"] == row["subject"] and edge["toId"] == row["source"],
                    "Edge.anchor")
    if "Case" in rec:
        delivery = next((p for p in parents if p.kind == "delivery"), None)
        if delivery:
            require(all(r["deliveryScope"] == delivery.scope[1] for r in rec["Case"]), "Case.deliveryScope")
    if "Observation" in rec:
        cases = {r["id"]: r for r in d["cases"]}
        seen = set()
        for obs in rec["Observation"]:
            key = obs["caseId"]
            require(key in cases and all(x in evidence for x in obs["evidenceRefs"]), "Observation")
            row = cases[key]
            if (row["owner"], row["due"], row["evidence"]) == (obs["owner"], obs["dueAt"], obs["evidenceRefs"]):
                seen.add(key)
        require(seen == cases.keys(), "Observation", "current observation per case")
    if "Condition" in rec:
        baseline = parents[0]
        base = {r["id"]: r for r in baseline.data["conditions"]}
        results = {r["id"]: r for r in d["results"]}
        for r in rec["Condition"]:
            key = r["conditionId"]
            require(key in base and base[key]["required"] == r["required"]
                    and base[key]["plan"] == r["dueAt"] and results[key]["evidence"] in r["evidenceRefs"]
                    and baseline.attr("validUntil", "conditions/" + key) == r["validUntil"], "Condition")
    if "Change" in rec:
        changes = {r["id"]: r for r in d["changes"]}
        for change in rec["Change"]:
            row = changes[change["changeId"]]
            for side in ("before", "after"):
                if row[side] is not None:
                    require(change[side + "Ref"] is not None, "Change." + side)
            if isinstance(change["normalizedDelta"], dict):
                for key in ("before", "after"):
                    if key in change["normalizedDelta"]:
                        require(change["normalizedDelta"][key] == row[key], "Change." + key)
    if "AuditProfile" in rec:
        require(len(rec["AuditProfile"]) == 1, "AuditProfile")
        ids = {r["id"] for r in d["contributions"]}
        require({r["workId"] for r in rec["Allocation"]} == ids, "Allocation")
        paths = {(r["workId"], tuple(r["pathIds"])) for r in rec["Allocation"]}
        require(len(paths) == len(rec["Allocation"]), "Allocation.pathIds")


def compare_evidence(rows, logical, key, evidence):
    refs = {r[key]: evidence.get(r["evidenceId"]) for r in logical}
    for row in rows:
        ref = refs[row["id"]]
        require(ref and row["evidence"] in (ref["evidenceId"], ref["locator"]), "Edge.evidenceId")
