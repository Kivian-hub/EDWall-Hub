"""Read-only project-local RDL and control register projections for the desktop Hub."""
from collections import Counter
import csv
import json

from .assignment_inventory import require


def sheet(file, name):
    import openpyxl
    book = openpyxl.load_workbook(file, read_only=True, data_only=True)
    try:
        return list(book[name].values)
    finally:
        book.close()


def assigned_site(folder, project, proposal):
    """Apply the named site limit before loading geometry or constructing views."""
    import re
    rows = sheet(folder / "11_Roles/Roles.xlsx", "Участники")
    roles = [row for row in rows if row[0] == "R12" and row[2] == project + "-R12"]
    require(len(roles) == 1 and proposal["role"] == "R12")
    modules = re.findall(r"\bM[0-9]{2}\b", roles[0][3])
    require(len(modules) == 1)
    module = modules[0]
    selected = [g for g in proposal["grants"] if g["scope"]["project"] == project
                and g["scope"]["module"] == module and g["scope"]["object_type"] == "installation"]
    require(selected)
    proposal["grants"] = selected
    return module


def coverage(folder):
    definitions = sheet(folder / "01_RDL/EDWall-RDL-1.1.xlsx", "Назначения")
    with (folder / "03_Input/CSV/Tags.csv").open(encoding="utf-8-sig", newline="") as stream:
        tags = csv.reader(stream, delimiter=";")
        next(tags)
        uses = Counter((v[2], v[4]) for v in tags)
    for row in definitions:
        if len(row) > 6 and row[3] == "TAG":
            code, rule, cls = row[1], row[2], row[6]
            yield code, rule, cls, uses[code, cls]


def exceptions(folder):
    source = folder / "11_Roles/Control/Control.xlsx"
    ranges = sheet(source, "Выдачи")[1:]
    changes = sheet(source, "Изменения")[1:]
    for row in ranges:
        if row[7] == "Выдан":
            continue
        for issued in ranges:
            if issued[7] != "Выдан" or issued[9] > row[9] or issued[1:4] != row[1:4]:
                continue
            start, end = max(row[4], issued[4]), min(row[5], issued[5])
            if start > end:
                continue
            history = [v for v in changes if v[4] == row[0]]
            require(history)
            event = max(history, key=lambda v: v[1])
            yield dict(rangeId=row[0], neighbor=issued[0], asOf=event[1], prefix=row[2], code=row[3],
                       start=start, end=end, overlap=end-start+1, owner=issued[6], state=event[5],
                       request=row[8], reason=event[6])


def comparison(row):
    model = json.loads(row["modelValues"])
    register = row["registryValues"].split(" | ")
    require(len(model) == len(register))
    changes = ["A"+str(i) for i, (item, value) in enumerate(zip(model, register), 1) if item[1] != value]
    if row["tag"] != row["modelTag"]:
        changes.append("tag")
    return dict(differences=len(changes), changedFields=", ".join(changes), differs=int(bool(changes)))


def sheet_status(row, cutoff):
    missing = []
    for index, label in [(13, "receipt"), (14, "document"), (15, "page")]:
        if not row[index] or index == 13 and str(row[index])[:10] > cutoff:
            missing.append(label)
    return dict(sheetReceived=str(row[13] or "")[:10], documentGap=int(bool(missing)),
                missingDocuments=", ".join(missing))



def risk_status(record, cutoff):
    """An open engineering issue may already have an assigned management action."""
    active = bool(record["openCount"])
    decided = bool(record.get("resource") and record.get("decision") and record.get("decisionDate")
                   and record["decisionDate"] <= cutoff)
    return {"needsDecision": int(active and not decided), "actionSet": int(active and decided)}


def reply_text(event):
    """Never infer a reply from a rule, owner or a different issue register."""
    if event.get("Событие") != "Ответ":
        return {}
    return {"responseText": next((event.get(k) for k in ("Текст ответа", "Суть ответа", "Ответ", "Текст")
                                   if event.get(k)), "")}
