from server.assignment_inventory import require

"""Training workbook readers for registers."""
import datetime as dt

from server.supply import day

from .inputs import sha, sheet, table


def span(a, b):
    return (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days


def technical(source):
    root = source.root
    put = source.put
    ctl = root / "Control/Control.xlsx"
    for row in source.controls:
        for role in ["R01", "R02"]:
            put(
                role,
                "Control / 8101",
                row[0] + "-" + row[4],
                row[2],
                dict(
                    document=row[0], line=row[4], tag=row[7], code=row[8], DN=row[9], unit=row[10], supplier=row[5]
                ),
                revision=row[1],
            )
    for row in sheet(ctl, "Выдачи"):
        put(
            "R07",
            "Control / Ranges",
            row[0],
            row[9],
            dict(rule=row[3], prefix=row[2], start=row[4], end=row[5], supplier=row[6], decision=row[8]),
            revision=row[10],
        )
    for row in table(root / "DS/Calendar.csv"):
        put(
            "R03",
            "DS / Calendar",
            row[2],
            row[3],
            dict(supplier=row[1], due=row[5], issued=row[6], decision=row[8]),
            revision=row[4],
            package=row[2],
            organization=row[1],
        )
    for row in table(root / "DS/R06/ME/Decisions.csv"):
        put(
            "R06",
            "DS / ME",
            row[0],
            row[1],
            dict(
                tag=row[5],
                field=row[6],
                previous=row[7],
                source1=row[8],
                source2=row[10],
                decision=row[12],
                reason=row[13],
            ),
            organization=row[2],
            discipline=row[3],
        )
    for path, sh in [("01_Clashes.xlsx", "Вход V1"), ("03_Recheck.xlsx", "Вход V2")]:
        for row in sheet(root / "Model" / path, sh):
            put(
                "R04",
                "Model / " + row[8],
                row[0],
                row[7],
                dict(
                    tag=row[3],
                    otherTag=row[4],
                    guidA=row[5],
                    guidB=row[6],
                    zone=row[1],
                    section=row[2],
                    x=row[9],
                    y=row[10],
                    z=row[11],
                ),
                revision=row[8],
                module=row[1],
            )
    for r in table(root / "History/Snapshots.csv"):
        put(
            "R05",
            "History / Snapshots",
            r[1],
            r[0],
            dict(
                tag=r[2],
                section=r[6],
                system=r[8],
                module=r[9],
                applicable=int(r[21]),
                filled=int(r[22]),
                checked=int(r[23]),
                valid=int(r[24]),
                owner=r[29],
            ),
            discipline=r[6],
            module=r[9],
            package=r[10],
            revision=r[0],
            organization=r[11],
        )
    for r in table(root / "History/Risks.csv"):
        put(
            "R08",
            "History / Risks",
            r[0],
            r[8],
            dict(section=r[1], package=r[2], due=r[3], owner=r[4], risk=1, decision=r[6]),
            discipline=r[1],
            package=r[2],
        )
    for r in table(root / "DS/R14/Comments.csv"):
        put(
            "R14",
            "DS / Comments",
            r[0],
            r[1],
            dict(issued=r[2], owner=r[6], tag=r[8], field=r[9], issue=r[11], due=r[12], previous=r[13]),
            organization=r[3],
            package=r[2],
        )


def field(source):
    root = source.root
    w = source.w
    put = source.put
    for v in ("00", "01"):
        for r in table(root / ("Supply/Contractor/Release_" + v + ".csv")):
            put(
                "R11",
                "Contractor / " + v,
                r[0],
                r[14],
                dict(tag=r[2], equipment=r[3], value=r[6], guid=r[7], document=r[11], page=r[12]),
                revision=v,
                organization="A",
            )
    for r in source.supply:
        if r["scope"]["object_type"] == "supply" and r["scope"]["organization"] == "V01":
            f = r["fields"]
            put(
                "R10",
                "Supply / V01",
                f["line"],
                f["received"],
                {
                    k: f[k]
                    for k in [
                        "equipment",
                        "tag",
                        "order",
                        "contract",
                        "package",
                        "due",
                        "received",
                        "accepted",
                        "queries",
                        "document",
                        "page",
                        "serial",
                    ]
                },
                contract=f["contract"],
                package=f["package"],
                module=f["module"],
                discipline=f["discipline"],
                revision="supply-01",
            )
    w = source.workbook
    for r in w["Площадка"][1:]:
        put(
            "R12",
            "Site / Inspection",
            r[0],
            r[6],
            dict(
                tag=r[2],
                actual=r[7],
                module=r[1],
                x=r[8],
                y=r[9],
                z=r[10],
                confirmed=day(r[12]),
                document=r[14],
                page=r[15],
            ),
            module=r[1],
        )
    for r in w["Передача"][1:]:
        put(
            "R13",
            "Supply / Transfer",
            r[0],
            r[6],
            dict(
                tag=r[3],
                equipment=r[4],
                system=r[1],
                subsystem=r[2],
                due=day(r[6]),
                passport=day(r[7]),
                operating=day(r[8]),
                sheet=day(r[10]),
                confirmed=day(r[11]),
                owner=r[13],
                period=r[12],
            ),
            package=r[5],
            organization=r[14],
        )
    assets = {r[0]: r for r in w["Активы"][1:]}
    for r in table(root / "Supply/EAM.csv"):
        asset = assets[r[0]]
        if [str(v or "") for v in asset] != r or not all(r):
            continue
        duty = [d for d in w["Обязательства"][1:] if d[0] == r[0]]
        if not all((d[8] for d in duty)):
            continue
        put(
            "R15",
            "EAM",
            r[0],
            max((day(d[8]) for d in duty)),
            dict(asset=r[1], tag=r[2], equipment=r[3], system=r[5], serial=r[7], period=r[8], criticality=r[9]),
        )


def enrich(source):
    pr = source.pr
    root = source.root
    data = source.data
    details = source.details
    w = source.w
    pic = source.preview
    equipment = {r[0]: r for r in table(root.parent / "03_Input/CSV/Equipment.csv")}
    details = {(r[0], r[1]): r for r in table(root / "History/Snapshots.csv")}
    for entry, roles in data:
        f = entry["fields"]
        if f.get("source") == "History / Snapshots":
            row = details[f["asOf"], f["id"]]
            if f["id"] in equipment:
                require(equipment[f["id"]][2] == f["tag"])
                f["equipment"] = equipment[f["id"]][1]
            f.update(withSource=int(row[25]), classId=row[4], guid=row[28], rule=row[5])
        if f.get("source") == "DS / Comments":
            response = next((r for r in table(root / "DS/R14/Responses.csv") if r[1] == f["id"]), None)
            f.update(
                repeated=int(bool(f["previous"])),
                age=(
                    dt.date.fromisoformat(response[8] if response else "2026-11-30")
                    - dt.date.fromisoformat(f["asOf"])
                ).days,
            )
        if f.get("source") == "History / Risks" and f["package"].startswith(pr + "-M01-"):
            f["modelPreview"] = sha(pic)
            f["modelRevision"] = "V3"
        if f.get("source") == "Site / Inspection":
            raw = next((v for v in w["Площадка"] if v[0] == f["id"]))
            supply = next((v for v in w["Поставки"] if v[0] == f["id"]))
            require(supply[7] == f["tag"])
            f.update(
                equipment=supply[8],
                deviations=int(raw[2] != raw[7] or raw[3:6] != raw[8:11]),
                confirmedCount=int(bool(f["confirmed"])),
                corrected=day(raw[11]),
                corrections=int(bool(raw[11])),
                plannedX=raw[3],
                plannedY=raw[4],
                plannedZ=raw[5],
                unconfirmed=int(not raw[12]),
            )
        if f.get("source") == "Supply / V01":
            f.update(
                receivedCount=int(bool(f["received"])),
                acceptedCount=int(bool(f["accepted"])),
                lateReceipt=bool(f["received"] and f["received"] > f["due"]),
            )
        if f.get("source") == "EAM":
            asset = next((r for r in w["Активы"] if r[0] == f["id"]))
            f.update(
                assetClass=asset[4],
                model=asset[6],
                evidence=" | ".join((d[9] for d in w["Обязательства"][1:] if d[0] == asset[0] and d[9])),
                applicable=10,
                filled=sum((bool(v) for v in asset)),
                ready=1,
            )


def history(source):
    root = source.root
    add = source.add
    for row in table(root / "History/IssueState.csv"):
        for role in ["R01", "R02", "R05", "R06"]:
            if role == "R01" and (row[6] != "VA" or row[4] != "M01"):
                continue
            if role == "R06" and row[6] != "ME":
                continue
            if role == "R02" and row[6] != "VA":
                continue
            add(
                role,
                "Issues",
                row[1],
                row[0],
                dict(
                    owner=row[3],
                    section=row[6],
                    rule=row[8],
                    priority=row[9],
                    due=row[10],
                    state=row[11],
                    age=int(row[12]),
                    overdue=int(row[13]),
                    closedCount=int(row[11] == "Закрыто"),
                ),
                revision=row[0],
                module=row[4],
                discipline=row[6],
            )
    for row in table(root / "History/Snapshots.csv"):
        for role in ["R01", "R06", "R07", "R11", "R10"]:
            if role == "R01" and (row[6] != "VA" or row[9] != "M01"):
                continue
            if role == "R06" and row[6] != "ME":
                continue
            if role == "R07" and row[3] != "HV":
                continue
            if role == "R10" and row[11] != "V01":
                continue
            if role == "R11" and row[11] != "A":
                continue
            add(
                role,
                "Quality",
                row[1],
                row[0],
                dict(
                    tag=row[2],
                    section=row[6],
                    code=row[3],
                    classId=row[4],
                    rule=row[5],
                    module=row[9],
                    applicable=int(row[21]),
                    filled=int(row[22]),
                    checked=int(row[23]),
                    valid=int(row[24]),
                    missingCount=int(row[21]) - int(row[22]),
                ),
                revision=row[0],
                discipline=row[6],
                module=row[9],
                package=row[10],
                organization=row[11],
            )
    for r in table(root / "DS/Calendar.csv"):
        for role in ["R05", "R08", "R14", "R16"]:
            if not r[6] and role != "R05":
                continue
            add(
                role,
                "DS",
                r[2],
                r[3],
                dict(
                    issued=r[6],
                    due=r[5],
                    supplier=r[1],
                    decision=r[8],
                    acceptedCount=int(r[8] == "Принят"),
                    returnedCount=int(r[8] == "Возвращён"),
                    overdue=int(bool(r[6] and r[6] > r[5])),
                ),
                organization=r[1],
                package=r[2],
                revision=r[4],
            )


def changes(source):
    root = source.root
    add = source.add
    for row in table(root / "DS/Manifest.csv"):
        add(
            "R03",
            "DS totals",
            row[0],
            None,
            dict(
                supplier=row[0][-1],
                tagCount=int(row[1]),
                equipmentCount=int(row[2]),
                documents=int(row[3]),
                links=sum((int(v) for v in row[3:6])),
                properties=int(row[6]) + int(row[7]),
            ),
            organization=row[0][-1],
            package=row[0],
        )
    for r in table(root / "DS/Comments.csv"):
        add(
            "R03",
            "Comments",
            r[0],
            r[1],
            dict(owner=r[6], issue=r[11], due=r[12], field=r[9], tag=r[8], previous=r[13]),
            package=r[2],
            organization=r[3],
        )
    for r in table(root / "DS/R14/Responses.csv"):
        add(
            "R14",
            "Responses",
            r[0],
            r[2],
            dict(issue=r[1], response=r[5], decision=r[7], issued=r[6]),
            organization=r[6][-1],
            package=r[6],
        )
    for r in table(root / "DS/R06/ME/Evidence.csv"):
        add(
            "R06",
            "Property sources",
            r[2] + "-" + r[4] + "-" + r[0],
            r[0],
            dict(tag=r[2], equipment=r[3], field=r[4], value=r[5], document=r[6], page=r[8], guid=r[9]),
            revision=r[7],
            package=r[1],
        )
    for r in sheet(root / "Control/Control.xlsx", "Изменения"):
        add("R07", "Changes", r[0], r[1], dict(event=r[3], rule=r[4], state=r[5], details=r[6], due=r[7]))
    for r in sheet(root / "Control/Control.xlsx", "Выдачи"):
        for role in ("R01", "R02"):
            add(
                role,
                "Ranges",
                r[0],
                r[9],
                dict(rule=r[3], prefix=r[2], start=r[4], end=r[5], decision=r[8]),
                revision=r[10],
            )
    for r in sheet(root / "Model/02_Replies.xlsx", "Ответы дисциплин"):
        add(
            "R04",
            "Replies",
            r[0],
            r[3],
            dict(owner=r[2], response=r[4], due=r[6], overdue=int(day(r[3]) > day(r[6]))),
            revision=r[1],
        )
    for r in sheet(root / "Model/03_Recheck.xlsx", "Контрольная выборка"):
        add(
            "R04",
            "Model properties",
            r[0],
            None,
            dict(equipment=r[2], guid=r[3], document=r[4], page=r[5], attribute=r[6], missing=r[7]),
            module=r[1],
        )


def observations(source):
    root = source.root
    add = source.add
    w = source.w
    cut = source.cut
    for r in w["Запросы"][1:]:
        for role in ["R09", "R10"] if r[1] == "V01" else ["R09"]:
            add(
                role,
                "Queries",
                r[2],
                r[6],
                dict(
                    line=r[0],
                    supplier=r[1],
                    issue=r[5],
                    due=day(r[7]),
                    response=day(r[8]),
                    closed=day(r[10]),
                    overdue=int(bool(r[8] and r[8] > r[7])),
                ),
                organization=r[1],
                package=r[3],
            )
    for r in w["Подрядчик"][1:]:
        add(
            "R11",
            "EPC",
            r[1],
            r[3],
            dict(
                line=r[0],
                issue=r[2],
                due=day(r[4]),
                closed=day(r[5]),
                owner=r[6],
                closedCount=int(bool(r[5])),
                overdue=int(not r[5] or r[5] > r[4]),
            ),
            organization="A",
        )
    for r in w["Передача"][1:]:
        for cut in ("2026-09-30", "2026-10-31", "2026-11-30"):
            obs = [day(r[i]) for i in [7, 8, 10, 11]]
            ready = all((v and v <= cut for v in obs)) and bool(r[12] and r[13])
            add(
                "R13",
                "Dossiers",
                r[0],
                cut,
                dict(
                    system=r[1],
                    subsystem=r[2],
                    equipment=r[4],
                    due=day(r[6]),
                    ready=int(ready),
                    missingCount=sum((not v or v > cut for v in obs)),
                    overdue=int(not ready and day(r[6]) < cut),
                ),
                revision=cut,
                organization=r[14],
                package=r[5],
            )
    for r in sheet(root / "IT/IT.xlsx", "Инциденты"):
        add(
            "R17",
            "Incident",
            r[0],
            r[1],
            dict(id=r[0], service=r[2], event=r[3], downtime=r[4], exchange=r[5], status=r[6]),
        )
    for r in sheet(root / "IT/IT.xlsx", "Наблюдения"):
        add(
            "R17",
            "Health",
            r[8],
            r[0],
            dict(
                service=r[1],
                version=r[2],
                minutes=r[3],
                downtime=r[4],
                milliseconds=r[5],
                backup=r[6],
                sync=r[7],
                exchange=r[8],
            ),
        )
    for r in sheet(root / "IT/IT.xlsx", "События"):
        add("R17", "Access", r[0], r[1], dict(event=r[0], date=r[1], outcome=r[5]))
