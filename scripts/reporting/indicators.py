from server.assignment_inventory import require

"""Training workbook readers for indicators."""
import collections
import datetime as dt
import itertools
import json
import re

from .inputs import sha, sheet, table


def span(a, b):
    return (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days


def control(source):
    root = source.root
    add = source.add
    data = source.data
    ranges = sheet(root / "Control/Control.xlsx", "Выдачи")
    controls = source.controls
    seen = {}
    for row in controls:
        doc, rev, date, ver, line, vendor, order, tag, code, dn, unit = row
        violations = source.findings[rev].get(line, [])
        for rule in violations or ["Clear"]:
            for role in ["R01", "R02"]:
                add(
                    role,
                    "Control checks",
                    doc + "-" + line,
                    date,
                    dict(
                        document=doc,
                        line=line,
                        tag=tag,
                        supplier=vendor,
                        rule=rule,
                        issue=rule != "Clear",
                        openCount=int(rule != "Clear"),
                        repeated=int(rule in seen.get(line, [])),
                        protocol=source.protocols[rev],
                        version=ver,
                    ),
                    revision=rev,
                )
        seen[line] = violations
    for row in ranges:
        for rec, roles in data:
            if rec["fields"].get("source") == "Control / Ranges" and rec["fields"]["id"] == row[0]:
                rec["fields"].update(
                    state=row[7],
                    overlap=sum(
                        (
                            max(0, min(row[5], r[5]) - max(row[4], r[4]) + 1)
                            for r in ranges
                            if r[7] == "Выдан" and r != row and (r[2:4] == row[2:4])
                        )
                    ),
                )
    for rec, roles in list(data):
        f = rec["fields"]
        if f.get("source") in ("Model / V1", "Model / V2"):
            add(
                "R04",
                "Clashes",
                f["id"],
                f["asOf"],
                {k: f[k] for k in ("tag", "otherTag", "guidA", "guidB", "zone", "section", "x", "y", "z")},
                revision=f["revision"],
                module=f["zone"],
            )


def quality(source):
    root = source.root
    add = source.add
    dates = source.dates
    for date in dates:
        folder = root / "DS" / date
        tags = table(folder / "Tags.csv")
        equipment = {(r[0], r[2]): r[3] for r in table(folder / "Equipment.csv")}
        props = collections.defaultdict(list)
        links = collections.defaultdict(list)
        for group in ["TagProps", "EqProps"]:
            for row in table(folder / (group + ".csv")):
                props[row[0], row[2], group].append(row)
        for file, idx, needed in [
            ("TagTag", 9, [3, 5, 6, 7, 8]),
            ("DocTag", 7, [3, 4, 5, 6]),
            ("DocDoc", 9, [3, 4, 6, 7, 8, 10]),
        ]:
            for row in table(folder / (file + ".csv")):
                links[row[0], row[idx]].append(int(all((row[i] for i in needed))))
        issued = {r[2] for r in table(root / "DS/Calendar.csv") if r[6] and r[6] <= date}
        for row in tags:
            package, org, tid = row[:3]
            link = links[package, tid]
            for group in ["TagProps", "EqProps"]:
                values = props[package, tid, group]
                fields = dict(
                    tag=row[3],
                    equipment=equipment.get((package, tid), ""),
                    section=row[11],
                    classId=row[6],
                    supplier=org,
                    registry=group,
                    guid=row[12],
                    applicable=8,
                    filled=sum((bool(r[7]) for r in values)),
                    missingCount=8 - sum((bool(r[7]) for r in values)),
                    checked=sum((bool(r[7]) for r in values)),
                    evidence=" | ".join(
                        (r[4] + " " + r[7] + " " + r[8] + "@" + r[9] + " / " + r[10] for r in values)
                    ),
                    decision=" ".join(sorted(set((r[11] for r in values if r[11])))),
                )
                if group == "TagProps":
                    fields.update(links=len(link), unproven=len(link) - sum(link))
                for role in ["R03"] + (["R11"] if org == "A" else []) + (["R14"] if package in issued else []):
                    add(
                        role,
                        "DS quality",
                        tid,
                        date,
                        fields,
                        organization=org,
                        revision=date,
                        discipline=row[11],
                        module=row[10],
                        package=package,
                    )


def overview(source):
    root = source.root
    add = source.add
    data = source.data
    dates = source.dates
    details = source.details
    for date in dates:
        aggregate = collections.defaultdict(collections.Counter)
        for r in details.values():
            if r[0] == date:
                aggregate[r[6], r[8]].update(
                    applicable=int(r[21]), filled=int(r[22]), checked=int(r[23]), valid=int(r[24]), tagCount=1
                )
        for (section, system), sums in aggregate.items():
            add(
                "R08",
                "Approved quality",
                date + section + system,
                date,
                dict(section=section, system=system, **sums),
                revision=date,
                discipline=section,
            )
        summary = collections.defaultdict(collections.Counter)
        for row in table(root / "History/IssueState.csv"):
            if row[0] == date:
                summary[row[6], row[4]].update(
                    openCount=int(row[11] == "Открыто"),
                    criticalOpen=int(row[11] == "Открыто" and row[9] == "Критическое"),
                    overdue=int(row[13]),
                )
        for (section, module), sums in summary.items():
            add(
                "R08",
                "Approved issues",
                date + section + module,
                date,
                dict(section=section, module=module, **sums),
                module=module,
                revision=date,
                discipline=section,
            )
        for rec, roles in list(data):
            f = rec["fields"]
            if f.get("source") == "EAM" and f["asOf"] <= date:
                add(
                    "R15",
                    "Accepted assets",
                    f["id"],
                    date,
                    dict(
                        asset=f["asset"],
                        equipment=f["equipment"],
                        assetClass=f["assetClass"],
                        system=f["system"],
                        ready=f["ready"],
                        evidence=f["evidence"],
                    ),
                    revision=date,
                )


def models_view(source):
    pr = source.pr
    root = source.root
    add = source.add
    dates = source.dates
    details = source.details
    models = source.models
    clashes = source.clashes
    subset = source.subset
    registry = source.registry
    checks = sheet(root / "Model/03_Recheck.xlsx", "Контрольная выборка")
    byid = {r[0]: r for r in checks}
    for ver, model in models.items():
        date = dates[0 if ver == "V1" else 2]
        path = root.parent / "07_3D" / (pr + ".ifc") if ver == "V1" else root / "Model/V2.ifc"
        add(
            "R04",
            "IFC versions",
            ver,
            date,
            dict(tagCount=len(model), sha256=sha(path), document=path.name, state="parsed"),
            revision=ver,
        )
        for direction, ids in [
            ("registryOnly", registry.keys() - model.keys()),
            ("modelOnly", model.keys() - registry.keys()),
        ]:
            for key in sorted(ids):
                row = registry.get(key)
                obj = model.get(key, {})
                module = row[8] if row else obj["module"]
                section = row[9] if row else obj["section"]
                add(
                    "R04",
                    "Unmatched",
                    key,
                    date,
                    dict(
                        tag=row[1] if row else obj["tag"],
                        guid=obj.get("guid", ""),
                        direction=direction,
                        module=module,
                        section=section,
                    ),
                    module=module,
                    discipline=section,
                    revision=ver,
                )
        groups = collections.defaultdict(collections.Counter)
        for key in byid.keys() - model.keys():
            row = byid[key]
            add(
                "R04",
                "IFC checks",
                key,
                date,
                dict(
                    tag=registry.get(key, ["", ""])[1],
                    equipment=row[2],
                    guid=row[3],
                    document=row[4],
                    page=row[5],
                    section=registry.get(key, [""] * 10)[9],
                    module=row[1],
                    mismatched=1,
                    changes="RecordId not found",
                ),
                revision=ver,
                module=row[1],
            )
        for key, obj in model.items():
            values = obj["EDWall_Properties"]
            counter = groups[obj["module"], obj["section"]]
            counter.update(
                applicable=8,
                filled=sum((bool(v) for _, v in values)),
                missingCount=8 - sum((bool(v) for _, v in values)),
                tagCount=1,
            )
            if key in byid:
                row = byid[key]
                origin = models["V1"].get(key, {})
                before = dict(origin.get("EDWall_Properties", []))
                after = dict(values)
                diff = {name: [v, after.get(name)] for name, v in before.items() if after.get(name) != v}
                f = dict(
                    tag=obj["tag"],
                    equipment=obj["equipment"],
                    guid=obj["guid"],
                    document=row[4],
                    page=row[5],
                    section=obj["section"],
                    module=obj["module"],
                    initial=origin.get("tag", ""),
                    registryTag=registry.get(key, ["", ""])[1],
                    referenceGuid=row[3],
                    missingCount=8 - len(values),
                    mismatched=int(
                        obj["tag"] != origin.get("tag")
                        or obj["equipment"] != row[2]
                        or obj["guid"] != row[3]
                        or bool(diff)
                    ),
                    changes=json.dumps(diff, ensure_ascii=False),
                    properties=json.dumps(after, ensure_ascii=False),
                    registryValues=" | ".join(registry.get(key, [])[10:18]),
                )
                add(
                    "R04",
                    "IFC checks",
                    key,
                    date,
                    f,
                    revision=ver,
                    module=obj["module"],
                    discipline=obj["section"],
                )
                if obj["section"] == "ME":
                    add("R06", "IFC checks", key, date, f, revision=ver, module=obj["module"], discipline="ME")
        for (module, section), counts in groups.items():
            add(
                "R04",
                "Model quality",
                module + section,
                date,
                dict(module=module, section=section, **counts),
                revision=ver,
                module=module,
                discipline=section,
            )
        for row in [r for r in details.values() if r[0] == date and r[6] == "VA" and (r[9] == "M01")]:
            obj = model[row[1]]
            require(obj["guid"] == row[28])
            add(
                "R01",
                "VA model",
                row[1],
                date,
                dict(
                    tag=row[2],
                    guid=obj["guid"],
                    modelTag=obj["tag"],
                    equipment=obj["equipment"],
                    modelValues=json.dumps(obj["EDWall_Properties"], ensure_ascii=False),
                    registryValues=" | ".join(row[13:21]),
                    document=row[26],
                    page=row[27],
                    section="VA",
                    module="M01",
                    matched=int(row[2] == obj["tag"]),
                ),
                revision=ver,
                module="M01",
                discipline="VA",
            )
        for pair in clashes:
            raw = next((v for v in subset("Clashes") if v["originalId"] == pair["id"]))
            active = pair["before" if ver == "V1" else "after"] == "intersection"
            add(
                "R04",
                "IFC pairs",
                pair["id"],
                date,
                dict(
                    zone=raw["zone"],
                    section=raw["section"],
                    guidA=pair["guidA"],
                    guidB=pair["guidB"],
                    state=pair["before" if ver == "V1" else "after"],
                    tag=raw["tag"],
                    otherTag=raw["otherTag"],
                    x=raw["x"],
                    y=raw["y"],
                    z=raw["z"],
                    openCount=int(active),
                    newCount=int(active and ver == "V2" and (pair["before"] == "clear")),
                    closedCount=int(not active and ver == "V2" and (pair["before"] == "intersection")),
                    evidence=json.dumps(pair["events"], ensure_ascii=False) if ver == "V2" else "",
                ),
                revision=ver,
                module=raw["zone"],
            )


def decisions(source):
    root = source.root
    add = source.add
    details = source.details
    subset = source.subset
    controls = source.controls
    for r in details.values():
        if r[6] == "VA" and r[9] == "M01":
            for i, v in enumerate(r[13:21]):
                if not v:
                    add(
                        "R01",
                        "Missing fields",
                        r[1],
                        r[0],
                        dict(tag=r[2], field="A" + str(i + 1), missingCount=1),
                        revision=r[0],
                        module="M01",
                        discipline="VA",
                    )
    for item in subset("Quality", "R01"):
        item.update(
            syntax=bool(re.fullmatch("[0-9]{2}-[0-9]{2}-[A-Z0-9]+-[A-Z]+-[0-9]{4}", item["tag"])),
            disciplineMatch=item["section"] == "VA" and item["module"] == "M01",
        )
    for r in table(root / "History/Events.csv"):
        if r[6] == "VA":
            add(
                "R02",
                "Issue journal",
                r[0],
                r[1],
                dict(
                    event=r[2],
                    owner=r[3],
                    tag=r[5],
                    rule=r[10],
                    priority=r[11],
                    due=r[12],
                    document=r[14],
                    page=r[15],
                ),
                revision=r[1],
                discipline="VA",
                module=r[7],
            )
    for item in subset("Issues"):
        item.update(openCount=int(item["state"] == "Открыто"), ruleOwner=item["rule"] + " / " + item["owner"])
    for r in sheet(root / "Control/Control.xlsx", "Редакции"):
        for role in ["R01", "R02", "R07", "R11"]:
            add(
                role,
                "Standard",
                r[3],
                r[1],
                dict(
                    classId=r[3],
                    code=r[4],
                    field=r[5],
                    propertyId=r[6],
                    unit=r[7],
                    allowedValues=r[8],
                    applicable=5,
                    filled=sum((bool(k) for k in r[4:9])),
                    criteria=" | ".join((v[1] for v in sheet(root / "Control/Control.xlsx", "Условия"))),
                ),
                revision=r[0],
                **{"organization": "A", "module": "M01"} if role == "R11" else {},
            )
    delivery = {v[2]: v for v in sheet(root / "Control/Control.xlsx", "СТДО")}
    previous = set()
    for rev, r in delivery.items():
        selected = [v for v in subset("Control checks", "R02") if v["revision"] == rev]
        errors = [v for v in selected if v["openCount"]]
        current = {(i["line"], i["rule"]) for i in errors}
        add(
            "R01",
            "Review trend",
            r[0],
            r[3],
            dict(
                document=r[1],
                openCount=len(current),
                closedCount=len(previous - current),
                newCount=len(current - previous),
                repeated=len(current & previous),
            ),
            revision=rev,
        )
        previous = current
        add(
            "R02",
            "Incoming check",
            r[0],
            r[3],
            dict(
                document=r[1],
                standard=r[4],
                due=r[8],
                owner="R02",
                openCount=len(errors),
                clean=int(not errors),
                state="findings" if errors else "clear",
                evidence=r[6],
            ),
            revision=rev,
        )
        for item in selected + [v for v in subset("Control checks", "R01") if v["revision"] == rev]:
            item.update(
                owner="R01",
                reviewer="R02",
                due=r[8],
                transfer=r[0],
                checkId="-".join((r[0], item["line"], item["rule"])),
                state="repeat" if item["repeated"] else "new" if item["openCount"] else "clear",
            )
        for rule in sorted(source.rules):
            add(
                "R07",
                "Rule checks",
                r[0] + rule,
                r[3],
                dict(
                    rule=rule,
                    version=r[4],
                    document=r[1],
                    openCount=sum((i["rule"] == rule for i in errors)),
                    applicable=1,
                    used=int(bool(selected)),
                    affected=len({i["line"] for i in selected}),
                ),
                revision=rev,
            )
    for v in subset("Changes"):
        v["affected"] = len({r[4] for r in controls if r[3] == "1.1a" and v["rule"] == "RG04" and (r[5] == "V02")})


def comments(source):
    root = source.root
    add = source.add
    dates = source.dates
    cut = source.cut
    for r in table(root / "DS/Checks.csv"):
        for role in ["R03", "R11", "R13", "R14"]:
            add(
                role,
                "DS requirements",
                r[0],
                dates[0],
                dict(rule=r[0], criterion=r[1], evidence=r[2]),
                **{"organization": "A", "module": "M01"} if role == "R11" else {},
            )
    for r in table(root / "DS/Events.csv"):
        if "Audit" in r[4] or "3D" in r[4]:
            add(
                "R03",
                "Check journal",
                r[1],
                r[0],
                dict(supplier=r[2], owner=r[3], event=r[4], evidence=r[5]),
                organization=r[2],
            )
    comments = table(root / "DS/Comments.csv")
    responses = table(root / "DS/Responses.csv")
    for r in table(root / "DS/R14/Comments.csv"):
        add(
            "R13",
            "Customer comments",
            r[0],
            r[1],
            dict(package=r[2], registry=r[7], field=r[9], rule=r[10], issue=r[11], due=r[12], previous=r[13]),
            organization=r[3],
            package=r[2],
        )
    for r in responses:
        add(
            "R03",
            "DS replies",
            r[0],
            r[2],
            dict(issue=r[1], owner=r[3], response=r[5], package=r[6], decision=r[7], decisionDate=r[8]),
            package=r[6],
        )
    for r in table(root / "DS/Decisions.csv"):
        for role in ["R03", "R06"]:
            links = [
                c
                for c in comments
                if c[3] == r[2]
                and c[9] == r[6].split()[0]
                and (c[7] == ("EqProps" if "издел" in r[6] else "TagProps"))
                and (c[1] <= r[1])
            ]
            due = links[-1][12] if links else ""
            add(
                role,
                "Technical reviews",
                r[0],
                r[1],
                dict(
                    tag=r[5],
                    owner=r[4],
                    field=r[6],
                    previous=r[7],
                    source1=r[8],
                    alternate=r[9],
                    source2=r[10],
                    state=r[11],
                    decision=r[12],
                    reason=r[13],
                    due=due,
                    deadlineSource=links[-1][0] if links else "",
                    unknownDue=int(not due),
                    overdue=int(bool(due and (r[1] if r[12] else cut) > due)),
                    closedCount=int(bool(r[12])),
                    openCount=int(not r[12]),
                ),
                discipline=r[3],
                organization=r[2],
            )


def customer(source):
    root = source.root
    add = source.add
    dates = source.dates
    comments = table(root / "DS/Comments.csv")
    responses = table(root / "DS/Responses.csv")
    for date in dates:
        calendar = table(root / "DS/Calendar.csv")
        for role in ["R03", "R05", "R08", "R13", "R14"]:
            scope = [r for r in calendar if r[3] <= date and (r[6] or role in ("R03", "R05"))]
            add(
                role,
                "Decisions by date",
                date,
                date,
                dict(
                    plannedToDate=len(scope),
                    issuedCount=sum((bool(r[6] and r[6] <= date) for r in scope)),
                    acceptedToDate=sum((r[8] == "Принят" and r[7] <= date for r in scope)),
                    returnedCount=sum((r[8] == "Возвращён" and r[7] <= date for r in scope)),
                ),
                revision=date,
            )
        for c in comments:
            if c[1] > date:
                continue
            closed = next(
                (
                    r[8]
                    for r in responses
                    if r[1] == c[0] and r[4] == c[4] and (r[7] == "Принят") and r[8] and (r[8] <= date)
                ),
                "",
            )
            for role in ["R03"] + (["R14"] if c[4] == "R14" else []):
                add(
                    role,
                    "Comment status",
                    c[0],
                    date,
                    dict(
                        openAtCut=int(not closed),
                        closedAtCut=int(bool(closed)),
                        age=span(closed or date, c[1]),
                        issue=c[11],
                        due=c[12],
                        closed=closed,
                    ),
                    revision=date,
                    package=c[2],
                )


def tables(source):
    pr = source.pr
    root = source.root
    add = source.add
    data = source.data
    dates = source.dates
    subset = source.subset
    comments = table(root / "DS/Comments.csv")
    for date in dates:
        folder = root / "DS" / date
        for group in ["Tags", "Equipment", "TagProps", "EqProps", "TagTag", "DocTag", "DocDoc"]:
            values = table(folder / (group + ".csv"))
            for org in ["A", "B"]:
                part = [v for v in values if v[1] == org]
                package = part[0][0]
                add(
                    "R03",
                    "DS tables",
                    package + group,
                    date,
                    dict(
                        supplier=org,
                        package=package,
                        registry=group,
                        records=len(part),
                        document=group + ".csv",
                        sha256=sha(folder / (group + ".csv")),
                    ),
                    organization=org,
                    package=package,
                )
            if group not in ("TagProps", "EqProps"):
                continue
            index = collections.defaultdict(list)
            for r in values:
                index[r[0], r[2]].append(r)
            for obj, roles in data:
                f = obj["fields"]
                if f.get("source") != "DS quality" or f["asOf"] != date or f["registry"] != group:
                    continue
                part = index[obj["scope"]["package"], f["originalId"]]
                rejected = {(c[2], c[7], c[8], c[9]) for c in comments if c[1] <= date}
                valid = [v for v in part if v[7] and all(v[8:11]) and ((v[0], group, v[3], v[4]) not in rejected)]
                f.update(
                    valid=len(valid),
                    qualityBasis="Q1/Q2 + source, revision, page + registered findings",
                    package=part[0][0],
                )
                if roles == ["R11"]:
                    f.pop("decision", None)
            for r in values:
                tagrow = next((v for v in table(folder / "Tags.csv") if v[2] == r[2]))
                if tagrow[11] == "ME" and tagrow[3] in {v[2] for v in table(root / "DS/R06/ME/Evidence.csv")}:
                    add(
                        "R06",
                        "ME attributes",
                        r[2] + r[4] + group,
                        date,
                        dict(
                            registry=group,
                            field=r[4],
                            tag=tagrow[3],
                            value=r[7],
                            document=r[8],
                            documentRevision=r[9],
                            page=r[10],
                            guid=tagrow[12],
                            decision=r[11],
                        ),
                        revision=date,
                        package=r[0],
                        discipline="ME",
                    )
        for r in subset("DS"):
            r.update(issuedCount=int(bool(r["issued"])), planned=1)
        for r in subset("DS / Calendar"):
            r.update(issuedCount=int(bool(r["issued"])), planned=1, acceptedCount=int(r["decision"] == "Принят"))
        for (pkg, section), rows in itertools.groupby(
            sorted(
                [v for v in table(root / "History/IssueState.csv") if v[0] == date], key=lambda r: (r[4], r[6])
            ),
            key=lambda r: (pr + "-" + r[4] + "-" + r[6], r[6]),
        ):
            add(
                "R08",
                "Package delays",
                pkg,
                date,
                dict(package=pkg, section=section, overdue=sum((int(v[13]) for v in rows))),
                revision=date,
                package=pkg,
            )
