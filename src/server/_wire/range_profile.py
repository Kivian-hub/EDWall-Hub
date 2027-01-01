# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Evaluate the Standard range/1 companion without running supplied mask code."""
import re
from collections import Counter
from datetime import date

from .validation import parse, require
from .projection import ID, SHA, _match, _shape, _text


def _date(s):
    require(_match(s, r"[0-9]{4}-[0-9]{2}-[0-9]{2}"), "range.date")
    try:
        date.fromisoformat(s)
    except ValueError:
        require(False, "range.date")
    return s


def check_ranges(raw, *, project_id, sources):
    """Require independently computed source hashes. Pin the profile bytes at the caller."""
    data = parse(raw)
    _shape(data, {"schema", "projectId", "recipient", "purpose", "revision", "digits", "sources",
                  "pbs", "ranges", "versions"}, "range")
    require(data["schema"] == "edwall.standard.range/1" and data["purpose"] == "E02"
            and data["recipient"] == "Audit", "range", "Audit range profile", "PROFILE_MISMATCH")
    require(_match(project_id, ID) and data["projectId"] == project_id,
            "range", "same project", "PROJECT_MISMATCH")
    require(type(sources) is dict and sources and all(_match(v, SHA) for v in sources.values())
            and sources == data["sources"], "range", "verified sources", "DIGEST_MISMATCH")
    require(type(data["digits"]) is int and 1 <= data["digits"] <= 9, "range.digits")
    pbs = data["pbs"]
    require(type(pbs) is dict and pbs, "range.pbs")
    for key, parts in pbs.items():
        require(type(parts) is list and len(parts) == 3 and all(_match(x, ID) for x in parts)
                and "-".join(parts) == key, "range.pbs")
    for key in ("ranges", "versions"):
        require(type(data[key]) is list and data[key], "range." + key)
    ranges = {}
    for row in data["ranges"]:
        _shape(row, set("code decision effective end id prefix recipient revision start status".split()), "range.row")
        require(all(_match(row[k], ID) for k in ("code", "decision", "id", "prefix", "recipient", "revision"))
                and row["prefix"] in pbs and row["id"] not in ranges and row["status"] in ("issued", "requested")
                and type(row["start"]) is int and type(row["end"]) is int
                and 0 < row["start"] <= row["end"] < 10 ** data["digits"], "range.row")
        _date(row["effective"])
        ranges[row["id"]] = row
    versions, dates = set(), set()
    for row in data["versions"]:
        _shape(row, set("classId code dn effective propertyId ranges revision slot sourceMask unit".split()),
               "range.version")
        require(all(_match(row[k], ID) for k in ("classId", "code", "propertyId", "revision", "slot"))
                and _text(row["unit"]) and _text(row["sourceMask"]) and row["revision"] not in versions
                and _date(row["effective"]) not in dates, "range.version")
        for k in ("ranges", "dn"):
            values = row[k]
            require(type(values) is list and values and all(_text(x) for x in values)
                    and len(values) == len(set(values)), "range.version")
        require(all(key in ranges and ranges[key]["status"] == "issued"
                    and ranges[key]["code"] == row["code"] for key in row["ranges"]), "range.version")
        dates.add(row["effective"])
        versions.add(row["revision"])
    require(data["revision"] in versions, "range.revision")
    return data


def intersections(data):
    """Report conflicts on each request date without enumerating individual numbers."""
    result = []
    for a in data["ranges"]:
        for b in data["ranges"]:
            if (a["status"], b["status"]) != ("issued", "requested"):
                continue
            if a["effective"] > b["effective"] or (a["prefix"], a["code"]) != (b["prefix"], b["code"]):
                continue
            low, high = max(a["start"], b["start"]), min(a["end"], b["end"])
            if low <= high:
                result.append(dict(left=a["id"], right=b["id"], start=low, end=high, count=high-low+1))
    return result


def evaluate(data, rows):
    """Return ordered reasons per input line. No source rewriting or acceptance."""
    require(type(rows) is list and rows, "range.rows")
    for row in rows:
        _shape(row, set("classId code date delivery dn document documentRevision line pbs projectId propertyId "
                        "recipient revision source tag unit".split()), "range.line")
        require(all(_text(row[k]) for k in ("document", "documentRevision", "line", "source", "delivery", "tag"))
                and isinstance(row["projectId"], str), "range.line")
    def key(r):
        return r["projectId"], r["document"], r["documentRevision"], r["tag"]
    counts = Counter(map(key, rows))
    results = []
    for r in rows:
        if r["projectId"] != data["projectId"]:
            results.append(["PROJECT"])
            continue
        when = _date(r["date"])
        version = max((v for v in data["versions"] if v["effective"] <= when),
                      key=lambda v: v["effective"], default=None)
        if not version:
            results.append(["revision"])
            continue
        errors = [k for k in ("classId", "code", "propertyId", "revision", "unit") if r[k] != version[k]]
        if r["dn"] not in version["dn"]:
            errors.append("DN")
        prefix, sep, number = r["tag"].rpartition("-" + version["code"] + "-")
        if not sep or not re.fullmatch(r"[0-9]{%d}" % data["digits"], number) or int(number) == 0:
            errors.append("MASK")
        else:
            if prefix != r["pbs"] or prefix not in data["pbs"]:
                errors.append("PBS")
            matches = [a for a in data["ranges"] if a["id"] in version["ranges"] and a["status"] == "issued"
                       and a["effective"] <= when and a["prefix"] == prefix and a["start"] <= int(number) <= a["end"]]
            if len(matches) != 1:
                errors.append("RANGE")
            elif matches[0]["recipient"] != r["recipient"]:
                errors.append("RECIPIENT")
        if counts[key(r)] > 1:
            errors.append("DUPLICATE")
        results.append(errors)
    return results
