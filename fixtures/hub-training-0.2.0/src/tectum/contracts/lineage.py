"""Validate materialized projections and their pinned input graph."""
from collections import defaultdict
from fractions import Fraction

from .validation import PROFILES, require, utc


def locators(p, parents):
    """Resolve local and input filenames without falling back to the newest revision."""
    sources, history = {}, {}
    for q in [p, *parents]:
        # Historical snapshots are addressable explicitly, not default candidates.
        if q is not p and q.kind == p.kind:
            history.update(q.sources)
            continue
        sources.update(getattr(q, "sources", {}))
        for name in q.files:
            if name != "data/payload.json":
                sources[q.manifest["packageId"], q.manifest["revision"], name] = q.sha
    p.sources = sources
    lookup = defaultdict(set)
    for key in sources:
        package, revision, name = key
        for path in (name, name.removeprefix("data/"), name.rsplit("/", 1)[-1]):
            lookup[path].add(key)
            lookup[f"{package}/{revision}/{path}"].add(key)
            if p.demo:
                lookup[f"{revision}/{path}"].add(key)
    for key in history:
        package, revision, name = key
        lookup[f"{package}/{revision}/{name}"].add(key)
    for table in ("matches", "cases", "edges", "conditions", "changes", "paths",
                  "results", "contributions"):
        for row in p.data.get(table, []):
            values = row.get("evidence", row.get("locators"))
            for value in values if isinstance(values, list) else [values]:
                if "#" not in value:
                    continue
                name, _, locator = value.partition("#")
                candidates = lookup[name]
                if table == "paths" and len(candidates) > 1:
                    candidates = {k for k in candidates if k[1] == row["revision"]}
                require(locator and len(candidates) == 1, table + ".evidence", "one source file")


def lineage(p, parents):
    kinds = [q.kind for q in parents]
    expected = PROFILES[p.kind]["parents"]
    if p.kind == "delivery":
        required = p.data["meta"]["mode"] == "delta" or (p.demo and p.manifest["revision"] == "R3")
        require(kinds == ["delivery"] or not kinds and not required, "delivery.inputs")
    else:
        history = p.kind == "findings" and kinds[-1:] == ["findings"]
        if history:
            require(parents[-1].data["meta"]["scope"] == p.data["meta"]["scope"], "findings.history")
        current = kinds[:-1] if history else kinds
        allowed = p.kind in ("findings", "baseline") and p.partial
        require(current == expected or allowed and current == [k for k in expected if k in current],
                "inputs", "ordered parents")
        if p.kind in ("findings", "baseline"):
            missing = {"MISSING_" + k.upper() for k in expected if k not in current}
            require(missing == {x for x in p.manifest["limitations"] if x.startswith("MISSING_")},
                    "limitations", "exact missing parents")
    for q in parents:
        require(q.manifest["payloadVersion"] == p.manifest["payloadVersion"], "inputs.version",
                "matching decoder", "UNSUPPORTED_SCHEMA")
        require(not q.manifest["synthetic"] or p.manifest["synthetic"], "synthetic")
        require(not q.partial or p.partial, "completeness")
        require(q.data["meta"]["asOf"] <= p.data["meta"]["asOf"], "inputs.asOf",
                "non-future input", "STALE_REVISION")
    if p.kind in ("baseline", "findings"):
        pins = {q.kind: q.sha for q in parents}
        for q in parents:
            if q.kind in ("delivery", p.kind):
                continue
            for ref in q.manifest["inputs"]:
                if ref["kind"] in pins and ref["kind"] != "findings":
                    require(pins[ref["kind"]] == ref["manifestSha256"], "inputs", "consistent pins")
    if p.kind == "impact":
        require(parents[0].sha != parents[1].sha, "inputs", "different baselines")
        for base, ready in zip(parents[:2], parents[2:]):
            require(ready.manifest["inputs"][0]["manifestSha256"] == base.sha, "readiness.inputs")


_DEFAULTS = dict(scopeId="equipment-loads", supplier="V1", stage="design", discipline="Механика")
_KEYS = dict(equipment="entity_id", loads="row_id", work="work_id", assignments="assignment_id")


def delivery(p, parents):
    meta = p.data["meta"]
    defaults = _DEFAULTS if p.demo and meta["scope"] == "station" else {}
    scope = [meta["scope"]]
    for name in _DEFAULTS:
        value = p.attrs.get(("meta", name))
        require(value is None or value["type"] == "text", "delivery." + name)
        scope.append(value["value"] if value else defaults.get(name))
    require(all(scope), "delivery.scope")
    p.scope = tuple(scope)
    if parents:
        require(parents[0].scope == p.scope, "delivery.scope", "same delivery scope")
    delta = meta["mode"] == "delta"
    for parent, name in p.attrs:
        if name == "deltaAction":
            require(delta and parent.startswith("facts/"), "deltaAction")
        elif name == "fullBase":
            require(delta and parent == "meta", "fullBase")
    if delta:
        prev = parents[0]
        base = p.attrs.get(("meta", "fullBase"))
        require(base and base["type"] == "ref" and base["value"] == prev.full_base
                and not prev.partial, "delivery.fullBase")
        p.full_base, p.rows = prev.full_base, prev.rows.copy()
    else:
        p.full_base, p.rows = p.sha, {}
    sources = {r["id"]: r for r in p.data["files"]}
    require(all(r["path"] in p.files and r["path"] != "data/payload.json" for r in sources.values()),
            "files.path")
    groups = defaultdict(dict)
    actions = {}
    for r in p.data["facts"]:
        require(r["source"] in sources, "facts.source")
        key = (sources[r["source"]]["type"], r["subject"])
        action = p.attrs.get(("facts/" + r["id"], "deltaAction"))
        if r["op"] == "remove":
            require(delta and not action and r["state"] == "na" and
                    all(r[k] is None for k in ("raw", "value", "unit")), "remove")
            op = "remove"
        else:
            require((r["state"] == "value") == (r["value"] is not None), "facts.state")
            if delta:
                require(action and action["type"] == "text" and action["value"] in ("add", "replace"),
                        "facts.deltaAction")
            op = action["value"] if delta else "add"
        require(actions.setdefault(key, op) == op and r["field"] not in groups[key], "facts", "one operation")
        groups[key][r["field"]] = r["value"]
    for key, fields in groups.items():
        op = actions[key]
        require((key in p.rows) == (op != "add"), "deltaAction", "applicable operation")
        primary = _KEYS.get(key[0]) if p.demo else None
        if op == "remove":
            if not primary:
                candidates = [field for field, value in p.rows[key].items() if value == key[1]]
                require(len(candidates) == 1, "remove.primary")
                primary = candidates[0]
            require(fields == {primary: None}, "remove.primary")
            del p.rows[key]
        else:
            if primary and primary in fields:
                require(fields[primary] == key[1], "facts.primary")
            if op == "replace":
                require(fields.keys() == p.rows[key].keys(), "replace", "whole row")
            p.rows[key] = fields


def reconciliation(data):
    by_unit = defaultdict(list)
    for r in data["contributions"]:
        require(len(r["locators"]) >= 1 + r["matches"], "contributions.locators")
        by_unit[r["unit"]].append(r)
    require(by_unit.keys() == {r["id"] for r in data["totals"]}, "totals.unit")
    for total in data["totals"]:
        rows = by_unit[total["id"]]
        for name in ("source", "joined", "assigned", "ambiguous", "unassigned"):
            field = "joined" if name == "joined" else "source"
            values = [Fraction(r[field]) for r in rows if name in ("source", "joined") or
                      r["distribution"] == name or name == "assigned" and
                      r["distribution"] in ("unique", "allocated")]
            require(sum(values) == Fraction(total[name]), "totals." + name)


def semantics(p, parents):
    d = p.data
    by_kind = {q.kind: q for q in parents}
    decisions = {r["id"]: r for r in d["decisions"]}
    for row in decisions.values():
        if row["expires"] is not None:
            utc(row["expires"], "decisions.expires")
            require(row["at"] < row["expires"], "decisions.expires")
        if row["replaces"] is not None:
            old = decisions.get(row["replaces"])
            require(old and old["subject"] == row["subject"] and old["version"] < row["version"],
                    "decisions.replaces")
    if p.kind == "delivery":
        delivery(p, parents)
    elif p.kind == "reconciliation":
        reconciliation(d)
    elif p.kind == "links":
        require(d["meta"]["snapshot"] is not None, "links.snapshot")
        for r in d["matches"]:
            require((r["state"] == "unmatched") == (r["subject"] is None), "matches.subject")
    elif p.kind == "findings":
        if "standard" in by_kind:
            rules = {r["id"] for r in by_kind["standard"].data["rules"]}
            require(all(r["rule"] in rules for r in d["cases"]), "cases.rule")
    elif p.kind == "baseline":
        require(all(r["start"] < r["end"] for r in d["edges"]), "edges.interval")
    elif p.kind == "readiness":
        works = {r["id"] for r in d["packages"]}
        conditions = {r["id"]: r["work"] for r in parents[0].data["conditions"]}
        require(all(r["work"] in works and r["work"] == conditions.get(r["id"]) for r in d["results"]),
                "results.work")
        require(conditions.keys() == {r["id"] for r in d["results"]} or p.partial, "results")
    elif p.kind == "impact":
        changes = {r["id"]: r for r in d["changes"]}
        edges = {q.manifest["revision"]: {e["id"]: e for e in q.data["edges"]} for q in parents[:2]}
        for path in d["paths"]:
            require(path["change"] in changes and path["revision"] in edges and len(edges) == 2, "paths")
            node = changes[path["change"]]["subject"]
            for edge_id in path["edges"]:
                edge = edges[path["revision"]].get(edge_id)
                require(edge and edge["src"] == node and edge["state"] == "confirmed", "paths.edges")
                node = edge["dst"]
            require(node == path["target"], "paths.target")
        require(all(r["change"] in changes for r in d["actions"]), "actions.change")
        tasks = {(r["change"], r["target"], r["discipline"]) for r in d["actions"]}
        require(len(tasks) == len(d["actions"]), "actions", "unique assignments")
