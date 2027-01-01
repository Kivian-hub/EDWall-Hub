# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Checks for detached monthly submission and procurement evidence, without mutating Hub state."""
from .validation import require
from .projection import ID, SHA, _match, _shape, _text
from .range_profile import _date

REGISTERS = {"Tags", "Equipment", "TagProps", "EqProps", "DocTag", "TagTag", "DocDoc"}


def check_submission(data, *, project_id, issued, verify):
    """Check one addressed seven-register release against service-owned evidence."""
    _shape(data, {"schema", "projectId", "packageId", "revision", "contractor", "asOf", "issued",
                  "registers", "approval", "state"}, "submission")
    require(data["schema"] == "edwall.ds-evidence/1" and data["projectId"] == project_id
            and all(_match(data[k], ID) for k in ("projectId", "packageId", "revision", "contractor")),
            "submission", "same project", "PROJECT_MISMATCH")
    require(data["state"] in ("issued", "returned", "accepted") and issued is True and callable(verify)
            and _match(data["approval"], ID), "submission", "presented R05 release", "ACCESS_DENIED")
    _date(data["issued"])
    _date(data["asOf"])
    _shape(data["registers"], REGISTERS, "submission.registers")
    for entry in data["registers"].values():
        _shape(entry, {"rows", "sha256"}, "submission.register")
        require(type(entry["rows"]) is int and entry["rows"] >= 0 and _match(entry["sha256"], SHA),
                "submission.register")
    require(verify(data) is True, "submission", "verified projection, recipient and approval", "ACCESS_DENIED")


def check_obligation(row, *, project_id, supply, terms):
    """Match a Hub projection to exactly one supply and the term effective on its due date."""
    _shape(row, {"projectId", "line", "vendor", "contract", "packageId", "code", "revision",
                 "due", "received", "fulfilled", "evidence"}, "obligation")
    require(all(_match(row[k], ID) for k in ("projectId", "line", "vendor", "contract", "packageId",
                                             "code", "revision")), "obligation")
    require(row["projectId"] == project_id and all(supply.get(k) == row[k] for k in
            ("projectId", "line", "vendor", "contract", "packageId")), "obligation", "same supply", "SCOPE_MISMATCH")
    due = _date(row["due"])
    applicable = [t for t in terms if all(t[k] == row[k] for k in ("projectId", "vendor", "contract", "code"))
                  and _date(t["effective"]) <= due]
    require(applicable, "obligation", "applicable contract", "REVISION_UNAVAILABLE")
    effective = max(t["effective"] for t in applicable)
    current = [t for t in applicable if t["effective"] == effective]
    require(len(current) == 1 and current[0]["revision"] == row["revision"],
            "obligation", "unique current term", "STALE_REVISION")
    received, fulfilled = row["received"], row["fulfilled"]
    if received is not None:
        _date(received)
    if fulfilled is not None:
        require(received is not None and _date(fulfilled) >= received and _text(row["evidence"]),
                "obligation", "receipt and evidence before completion")
    return {"lateReceipt": received is not None and received > due,
            "lateCompletion": fulfilled is not None and fulfilled > due, "open": fulfilled is None}


def screen_asset(dossier, expected, actual, *, as_of):
    """Compare one bound asset at a cut-off. A missing observation is not a positive match."""
    _date(as_of)
    keys = {"projectId", "line", "asset", "tag", "equipment", "classId", "subsystem",
            "model", "serial", "interval", "criticality"}
    _shape(expected, keys, "asset")
    if actual is not None:
        _shape(actual, keys, "asset")
    dates = ("passport", "operation", "asBuilt", "confirmed")
    _shape(dossier, set(dates) | {"projectId", "line", "interval", "owner"}, "dossier")
    require(all(_match(expected[k], ID) and dossier[k] == expected[k] for k in ("projectId", "line")),
            "dossier", "same project and line", "SCOPE_MISMATCH")
    gaps = [k for k in dates if dossier[k] is None or _date(dossier[k]) > as_of]
    if type(dossier["interval"]) is not int or dossier["interval"] <= 0 or not _text(dossier["owner"]):
        gaps.append("maintenance")
    mismatches = sorted(k for k in keys if not actual or not _text(expected[k]) or actual[k] != expected[k])
    if str(dossier["interval"]) != expected["interval"] and "interval" not in mismatches:
        mismatches.append("interval")
    return {"ready": not gaps, "eligible": not gaps and not mismatches, "gaps": gaps, "differences": mismatches}
