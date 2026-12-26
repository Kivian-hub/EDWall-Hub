"""Read-only compatibility for the two synthetic 1.0.0 examples."""
import csv
import io
from collections import Counter
from .validation import parse, require


def decode(p, parents):
    require(p.manifest["synthetic"] and p.manifest["projectId"] == "PS-01"
            and p.kind in ("delivery", "reconciliation"), "legacy", "demo decoder", "UNSUPPORTED_SCHEMA")
    if p.kind == "delivery":
        require(not parents and set(p.files) == {"data/assignments.csv", "data/work.csv"}, "legacy.files")
        tables = {}
        for name, fields in (("assignments", ["assignment_id", "work_id", "contractor"]),
                             ("work", ["work_id", "cost", "currency"])):
            stream = io.StringIO(p.files["data/" + name + ".csv"].decode("utf8"))
            reader = csv.DictReader(stream, strict=True)
            require(reader.fieldnames == fields, "legacy.header")
            tables[name] = list(reader)
            require(all(None not in row and all(row.values()) for row in tables[name]), "legacy.row")
        return tables
    require(set(p.files) == {"data/audit.json"} and len(parents) == 1 and parents[0].kind == "delivery"
            and parents[0].manifest["payloadVersion"] == "1.0.0", "legacy.inputs")
    work = parents[0].data["work"]
    matches = Counter(r["work_id"] for r in parents[0].data["assignments"])
    result = parse(p.files["data/audit.json"])
    rows = []
    for i, r in enumerate(work, 2):
        n = matches[r["work_id"]]
        rows.append(dict(key=r["work_id"], source=r["cost"], matches=n,
                         contribution=str(int(r["cost"]) * n), locator=f"work.csv#B{i}",
                         allocation="unique" if n == 1 else "ambiguous" if n else "unassigned"))
    totals = {key: str(sum(int(r["source"]) for r in rows if r["allocation"] == group))
              for key, group in (("uniqueAllocation", "unique"), ("ambiguous", "ambiguous"),
                                 ("unassigned", "unassigned"))}
    require(result == dict(unit="CU", grain="work_id", scope="PS-01-R2-AUDIT", rows=rows,
                           sourceTotal=str(sum(int(r["source"]) for r in rows)),
                           joinedTotal=str(sum(int(r["contribution"]) for r in rows)), **totals),
            "legacy.audit")
    return result
