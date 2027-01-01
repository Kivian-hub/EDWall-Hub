from server.assignment_inventory import require

"""Training workbook readers for trends."""
import datetime as dt
import json
import zipfile

from server.supply import day

from .inputs import sha, sheet, table


def span(a, b):
    return (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days


def contracts(source):
    root = source.root
    add = source.add
    w = source.w
    cut = source.cut
    subset = source.subset
    for f in subset("Queries"):
        f.update(package=next((v[3] for v in w["Запросы"] if v[2] == f["originalId"])))
        f.update(
            age=span(f["closed"] or cut, f["asOf"]),
            answered=int(bool(f["response"])),
            openCount=int(not f["closed"]),
            closedCount=int(bool(f["closed"])),
        )
    for f in subset("Site / Inspection"):
        f.update(
            inspected=int(bool(f["asOf"])),
            notInspected=int(not f["asOf"]),
            deviations=int(bool(f["asOf"]) and f["deviations"]),
            unconfirmed=int(not f["confirmed"]),
        )
    for f in subset("Contractor / 00") + subset("Contractor / 01"):
        add(
            "R11",
            "Contractor history",
            f["id"],
            f["asOf"],
            {k: f[k] for k in ("tag", "equipment", "value", "guid", "document", "page")},
            revision=f["revision"],
            organization="A",
        )
    for f in subset("EAM"):
        f.update(documented=int(bool(f["evidence"])))
    for role in ["R09", "R10"]:
        for r in w["Требования"][1:]:
            if role == "R10" and r[1] != "V01":
                continue
            add(
                role,
                "Supplier requirements",
                r[0] + r[3],
                r[5],
                dict(
                    contract=r[0],
                    supplier=r[1],
                    code=r[3],
                    requirement=r[6],
                    format=r[7],
                    criterion=r[8],
                    due=r[9],
                ),
                contract=r[0],
                revision=r[4],
                organization=r[1],
            )
    equips = {v[0]: v for v in table(root.parent / "03_Input/CSV/Equipment.csv")}
    for r in w["Поставки"][1:]:
        raw = equips.get(r[6], [None] * 15)
        add(
            "R09",
            "Equipment register",
            r[0],
            cut,
            dict(
                equipment=r[8],
                tag=r[7],
                supplier=r[1],
                package=r[3],
                applicable=8,
                filled=sum((bool(x) for x in raw[7:15])),
                properties=" | ".join((x or "" for x in raw[7:15])),
            ),
            package=r[3],
            organization=r[1],
            contract=r[4],
            module=r[5],
        )
    for f in subset("Supply / Transfer"):
        r = next((v for v in w["Поставки"] if v[0] == f["id"]))
        add(
            "R16",
            "Contract deliveries",
            f["id"],
            f["asOf"],
            dict(
                contract=r[4],
                supplier=r[1],
                package=r[3],
                line=r[0],
                passport=f["passport"],
                operating=f["operating"],
                sheet=f["sheet"],
                confirmed=f["confirmed"],
                due=f["due"],
            ),
            organization=r[1],
            contract=r[4],
            package=r[3],
            module=r[5],
        )
    for r in source.supply:
        f = r["fields"]
        if f["source"] != "Supply / Obligations":
            continue
        if any((f[n] for n in ("outstanding", "lateReceipt", "lateCompletion"))):
            add(
                "R16",
                "Contract deviations",
                f["id"],
                cut,
                {
                    k: f[k]
                    for k in (
                        "line",
                        "supplier",
                        "contract",
                        "package",
                        "code",
                        "term",
                        "due",
                        "received",
                        "fulfilled",
                        "outstanding",
                        "lateReceipt",
                        "lateCompletion",
                        "missing",
                        "evidence",
                    )
                },
                organization=f["supplier"],
                contract=f["contract"],
                package=f["package"],
            )


def assets(source):
    root = source.root
    add = source.add
    dates = source.dates
    w = source.w
    cut = source.cut
    subset = source.subset
    eam = {r[0]: r for r in table(root / "Supply/EAM.csv")}
    ready = {r["id"]: r["asOf"] for r in subset("EAM")}
    for date in dates:
        for r in w["Активы"][1:]:
            line = r[0]
            mapped = eam.get(line, [])
            due = [v for v in w["Обязательства"][1:] if v[0] == line]
            fields = [w["Активы"][0][i] for i, v in enumerate(r) if not v]
            reasons = list(fields)
            if not mapped:
                reasons.append("No EAM row")
            elif mapped[1] != r[1]:
                reasons.append("Asset ID mismatch")
            elif mapped != [str(v or "") for v in r]:
                reasons.append("EAM fields differ")
            documented = all((v[8] and day(v[8]) <= date for v in due))
            if not documented:
                reasons.append("Documents incomplete")
            accepted = int(line in ready and ready[line] <= date)
            require(accepted == int(not reasons))
            status = dict(
                assetClass=r[4] or "—",
                documented=int(documented),
                ready=accepted,
                missingCount=len(reasons),
                missingAssets=1 - accepted,
                applicable=len(r),
                filled=sum((bool(x) for x in r)),
                reason=" / ".join(reasons) or "Ready",
            )
            if date == cut:
                if mapped and mapped[1] != r[1]:
                    status.update(expectedId=r[1], receivedId=mapped[1])
                add("R15", "Asset screening", line, date, status, revision=date)
            add("R15", "Asset trend", line, date, status, revision=date)


def schedule(source):
    add = source.add
    dates = source.dates
    clashes = source.clashes
    w = source.w
    cut = source.cut
    subset = source.subset
    calendar = table(source.root / "DS/Calendar.csv")
    for date in dates:
        for r in w["Площадка"][1:]:
            inspected = int(bool(r[6] and day(r[6]) <= date))
            deviation = inspected * int(r[2] != r[7] or r[3:6] != r[8:11])
            add(
                "R12",
                "Inspection trend",
                r[0],
                date,
                dict(
                    module=r[1],
                    inspected=inspected,
                    notInspected=1 - inspected,
                    deviations=deviation,
                    corrections=int(bool(r[11] and day(r[11]) <= date)),
                    confirmedCount=int(bool(r[12] and day(r[12]) <= date)),
                ),
                module=r[1],
                revision=date,
            )
        for r in w["Поставки"][1:]:
            for role in ["R09"] + (["R10"] if r[1] == "V01" else []):
                add(
                    role,
                    "Delivery trend",
                    r[0],
                    date,
                    dict(
                        supplier=r[1],
                        package=r[3],
                        planned=int(day(r[13]) <= date),
                        receivedCount=int(bool(r[14] and day(r[14]) <= date)),
                        reviewedCount=int(bool(r[15] and day(r[15]) <= date)),
                        acceptedCount=int(bool(r[16] and day(r[16]) <= date)),
                    ),
                    revision=date,
                    organization=r[1],
                    contract=r[4],
                    package=r[3],
                )
        for r in w["Обязательства"][1:]:
            add(
                "R16",
                "Obligation trend",
                r[0] + r[4],
                date,
                dict(
                    contract=r[2],
                    code=r[4],
                    planned=int(day(r[6]) <= date),
                    fulfilledCount=int(bool(r[8] and day(r[8]) <= date)),
                ),
                revision=date,
                organization=r[1],
                contract=r[2],
                package=r[3],
            )
        for role in ["R05", "R08"]:
            summary = {
                "DS": (
                    len([r for r in calendar if r[3] == date and r[6]]),
                    sum((r[8] == "Принят" and r[3] == date for r in calendar)),
                ),
                "Supply": (
                    len(w["Поставки"]) - 1,
                    sum((bool(r[16] and day(r[16]) <= date) for r in w["Поставки"][1:])),
                ),
                "Installation": (
                    len(w["Поставки"]) - 1,
                    sum((bool(r[12] and day(r[12]) <= date) for r in w["Площадка"][1:])),
                ),
                "Dossiers": (
                    len(w["Поставки"]) - 1,
                    sum((r["ready"] for r in subset("Dossiers") if r["asOf"] == date)),
                ),
                "3D": (len(clashes), sum((p["after" if date == cut else "before"] == "clear" for p in clashes))),
            }
            for name, (total, done) in summary.items():
                add(
                    role,
                    "Project indicators",
                    name,
                    date,
                    dict(area=name, applicable=total, filled=done, missingCount=total - done),
                    revision=date,
                )


def service(source):
    root = source.root
    add = source.add
    data = source.data
    subset = source.subset
    for r in subset("Dossiers"):
        r["planned"] = int(r["due"] <= r["asOf"])
    for row in sheet(root / "IT/IT.xlsx", "Восстановление"):
        path = root / "IT" / row[2]
        require("11_Roles/IT/" + row[2] in source.files and row[4] == "TEST-" + source.pr)
        with zipfile.ZipFile(path) as archive:
            expected, name = archive.read("SHA256SUMS.txt").decode().split()
            require(name == "Config.csv")
        task = dict(
            archive=row[2],
            service="Restore",
            approval=row[3],
            stand=row[4],
            expected=expected,
            outcome="pending",
            archiveSha256=sha(path),
        )
        for category in ("Restore", "Service"):
            add("R17", category, row[0], row[1], task)
    for entry, roles in list(data):
        v = entry["fields"].get("event", "")
        if roles == ["R17"] and v.startswith(("Incident {", "Access {", "Health {")):
            obj = json.loads(v.split(" ", 1)[1])
            add(
                "R17",
                "Service",
                v.split(" ", 1)[0],
                obj["date"],
                dict(
                    service=obj.get("service", "Access"),
                    outcome=obj.get("outcome", obj.get("status", obj.get("sync", ""))),
                    exchange=obj.get("exchange", ""),
                ),
            )


def references(source):
    root = source.root
    add = source.add
    dates = source.dates
    models = source.models
    subset = source.subset
    for r in table(root / "DS/Events.csv"):
        if "Audit" not in r[4]:
            continue
        for role in ["R03", "R06"]:
            package = r[1] + "-" + r[2]
            tags = [
                v
                for v in table(
                    root / "DS" / (r[0][:7] + ("-30" if r[0][5:7] in ("09", "11") else "-31")) / "Tags.csv"
                )
                if v[0] == package and (role == "R03" or v[11] == "ME")
            ]
            if not tags:
                continue
            add(
                role,
                "Review evidence",
                package + r[0],
                r[0],
                dict(
                    origin="Audit",
                    package=package,
                    sourceVersion=package.split("-")[-2],
                    state=r[4],
                    evidence=r[5],
                    tagCount=len(tags),
                    scope="ME" if role == "R06" else "DS",
                    sha256=sha(root / "DS/Events.csv"),
                ),
                organization=r[2],
                package=package,
                revision=package.split("-")[-2],
            )
    for ver, model in models.items():
        date = dates[0 if ver == "V1" else 2]
        for v in table(root / "DS" / date / "Tags.csv"):
            obj = model.get(v[2])
            for role in ["R03"] + (["R06"] if v[11] == "ME" else []):
                add(
                    role,
                    "Review evidence",
                    v[2],
                    date,
                    dict(
                        origin="3D",
                        package=v[0],
                        sourceVersion=ver,
                        tag=v[3],
                        section=v[11],
                        registryGuid=v[12],
                        guid=obj["guid"] if obj else "",
                        state="missing"
                        if not obj
                        else "matched"
                        if obj["guid"] == v[12] and obj["tag"] == v[3]
                        else "mismatch",
                        sha256=next((t["sha256"] for t in subset("IFC versions") if t["revision"] == ver)),
                    ),
                    organization=v[1],
                    package=v[0],
                    revision=ver,
                    discipline=v[11],
                )
    for f in subset("Package delays"):
        f["periodPackage"] = f["asOf"] + " / " + f["package"]


def progress(source):
    root = source.root
    add = source.add
    dates = source.dates
    details = source.details
    cut = source.cut
    for row in details.values():
        if row[0] == cut and row[11] == "V01" and (int(row[21]) > int(row[22])):
            gaps = [f"A{i}" for i, v in enumerate(row[13:21], 1) if not v]
            require(len(gaps) == int(row[21]) - int(row[22]))
            add(
                "R10",
                "Supplier gaps",
                row[1],
                cut,
                dict(
                    tag=row[2],
                    supplier="V01",
                    module=row[9],
                    field=", ".join(gaps),
                    missingCount=len(gaps),
                    section=row[6],
                    classId=row[4],
                ),
                revision=cut,
                organization="V01",
                module=row[9],
                discipline=row[6],
                package=row[10],
            )
    for row in table(root / "DS/Calendar.csv"):
        add(
            "R05",
            "Project indicators",
            row[2],
            row[3],
            dict(
                area="DS / " + row[1],
                supplier=row[1],
                package=row[2],
                state=row[8],
                applicable=1,
                filled=int(row[8] == "Принят"),
                missingCount=int(row[8] != "Принят"),
            ),
            revision=row[4],
            organization=row[1],
            package=row[2],
        )
    for section in sorted({v[6] for v in details.values()}):
        for date in dates:
            selected = [v for v in details.values() if v[0] == date and v[6] == section]
            sums = dict(
                zip(
                    ("applicable", "filled", "checked", "valid"),
                    [sum((int(v[i]) for v in selected)) for i in range(21, 25)],
                )
            )
            add(
                "R05",
                "Project indicators",
                section,
                date,
                dict(area="Quality / " + section, section=section, **sums),
                revision=date,
                discipline=section,
            )


def issued(source):
    root = source.root
    add = source.add
    dates = source.dates
    calendar = table(source.root / "DS/Calendar.csv")
    for r in calendar:
        if not (r[6] and r[7] and (r[8] in ("Принят", "Возвращён"))):
            continue
        add(
            "R05",
            "Release decisions",
            r[2],
            r[7],
            dict(
                package=r[2],
                supplier=r[1],
                issued=r[6],
                decisionDate=r[7],
                decision=r[8],
                reason=r[9],
                acceptedCount=int(r[8] == "Принят"),
                returnedCount=int(r[8] == "Возвращён"),
            ),
            status="approved",
            organization=r[1],
            revision=r[4],
            package=r[2],
        )
        if r[1] != "A" or r[8] != "Принят":
            continue
        folder = root / "DS" / r[3]
        tags = {v[3]: v for v in table(folder / "Tags.csv") if v[0] == r[2] and v[1] == "A" and (v[10] == "M01")}
        for v in table(folder / "TagTag.csv"):
            if v[0] != r[2] or v[1] != "A" or v[3] not in tags or (v[5] not in tags):
                continue
            require(tags[v[3]][2] == v[9] and all(v[6:9]))
            add(
                "R11",
                "Accepted interfaces",
                v[2],
                r[7],
                dict(
                    tag=v[3],
                    guid=tags[v[3]][12],
                    relationship=v[4],
                    otherTag=v[5],
                    otherGuid=tags[v[5]][12],
                    document=v[6],
                    documentRevision=v[7],
                    page=v[8],
                    decision=r[8],
                    decisionDate=r[7],
                    package=r[2],
                    supplier="A",
                    module="M01",
                ),
                status="accepted",
                revision=r[4],
                organization="A",
                module="M01",
                package=r[2],
            )
    for date in dates:
        rows = [v for v in calendar if v[3] == date]
        add(
            "R08",
            "Release summary",
            date,
            date,
            dict(
                planned=len(rows),
                issuedCount=sum((bool(v[6] and v[6] <= date) for v in rows)),
                acceptedCount=sum((v[8] == "Принят" and v[7] <= date for v in rows)),
            ),
            revision=date,
            status="approved",
        )


def gaps(source):
    root = source.root
    add = source.add
    details = source.details
    models = source.models
    w = source.w
    cut = source.cut
    subset = source.subset
    for f in subset("Dossiers"):
        r = next((v for v in w["Передача"][1:] if v[0] == f["originalId"]))
        docs = [w["Передача"][0][i] for i in [7, 8, 10, 11] if not r[i] or day(r[i]) > f["asOf"]]
        attrs = [w["Передача"][0][i] for i in [12, 13] if not r[i]]
        require(f["missingCount"] == len(docs) and bool(f["ready"]) == (not docs and (not attrs)))
        f.update(
            missingDocuments=" / ".join(docs),
            missingAttributes=" / ".join(attrs),
            missingAttributesCount=len(attrs),
            gapCount=len(attrs) + len(docs),
            reason=" / ".join(docs + attrs),
            tag=r[3],
        )
    for f in subset("Queries"):
        f.update(responseDate=f["response"] or "—", unanswered=1 - f["answered"])
    for r in table(root / "History/IssueState.csv"):
        if r[0] != cut or r[6] != "ME" or r[11] != "Открыто":
            continue
        original = details[cut, r[2]]
        obj = models["V2"].get(r[2])
        guid = original[28]
        match = bool(obj and obj["guid"] == guid and (obj["tag"] == original[2]))
        add(
            "R06",
            "Located issues",
            r[1],
            cut,
            dict(
                tag=original[2],
                sourceId=r[2],
                guid=guid if match else "",
                module=r[4],
                section=r[6],
                rule=r[8],
                owner=r[3],
                due=r[10],
                state=r[11],
                openCount=1,
                overdue=int(r[13]),
                location=r[4] + " / " + guid if match else "Unmatched",
                matched=match,
            ),
            revision="V2",
            discipline="ME",
            module=r[4],
        )
    for item in subset("Standard", "R11"):
        require(item["revision"] in ("1.1", "1.1a"))
