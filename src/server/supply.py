"""Read-only supply register adapter and dated contract checks. Source decisions stay upstream."""
from datetime import date, datetime
from collections import defaultdict

from .assignment_inventory import require, resource


def day(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if value is None or value == "":
        return ""
    require(isinstance(value, str))
    return date.fromisoformat(value.split(" ")[0]).isoformat()


def index(rows, columns):
    result = {}
    for row in rows:
        key = tuple(row[i] for i in columns)
        require(all(key) and key not in result)
        result[key] = row
    return result


def _group(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row[0]].append(row)
    return groups


def records(project, sheets, tags, edition):
    """Resolve Supply 1.1 rows by IDs and effective date, never by worksheet order."""
    orders = index(sheets["Заявки"][1:], [0])
    supply = index(sheets["Поставки"][1:], [0])
    conditions = index(sheets["Требования"][1:], [0, 1, 3, 5])
    duties = index(sheets["Обязательства"][1:], [0, 4])
    deliveries = index(sheets["Передача"][1:], [0])
    assets = index(sheets["Активы"][1:], [0])
    issues = _group(sheets["Запросы"][1:])
    versions = _group(sheets["Ревизии"][1:])
    require(supply and set(supply) == set(deliveries) == set(assets))
    require(set(duties) == {(row, k) for row, in supply for k in ("PS", "OP", "EX")})
    require(all((row,) in supply for row in set(issues) | set(versions)))
    for (line,), row in supply.items():
        vendor, request, package, contract, module, tag_id, tag, equipment = row[1:9]
        require(line.startswith(project + "-") and tag_id.startswith(project + "-"))
        require(list(orders[request,][1:5]) == [package, contract, vendor, module])
        source = tags[tag_id]
        require(source[1] == tag and source[8] == module)
        transfer, asset = deliveries[line,], assets[line,]
        require(list(transfer[3:6]) == [tag, equipment, package] and transfer[14] == vendor)
        require(list(asset[2:4]) == [tag, equipment])
        common = dict(project=project, organization=vendor, contract=contract, discipline=source[9],
                      module=module, package=package, revision=edition)
        base = dict(line=line, supplier=vendor, contract=contract, package=package, module=module,
                    discipline=source[9], request=request, order=row[10], tag=tag, equipment=equipment,
                    revision=edition, sourceId=tag_id)
        passports = []
        for item in versions[line]:
            require(list(item[1:5]) == [vendor, tag, equipment, package])
            if item[5] == "PS":
                passports.append(item)
        passports.sort(key=lambda item: (day(item[7]), item[6]))
        queries = issues[line]
        require(all(list(item[1:2]) + list(item[3:5]) == [vendor, package, tag] for item in queries))
        latest = passports[-1] if passports else None
        detail = dict(base, serial=asset[7] or "", document=latest[8] if latest else "",
                      page=latest[9] if latest else "", passportRevision=latest[6] if latest else "",
                      currentSerial=(latest[10] or "") if latest else "", received=day(row[14]),
                      reviewed=day(row[15]), accepted=day(row[16]), due=day(row[13]),
                      editions=" | ".join(f"{r[6]} {r[8]} #{r[9]} {r[10]} {day(r[12])} {r[13]}" for r in passports),
                      queries=" | ".join(f"{r[2]} {r[5]} {day(r[6])} / {day(r[7])} / {day(r[10])} {r[11]}"
                                         for r in queries), source="Supply / Deliveries")
        yield _record(common, "supply", line, "accepted" if row[16] else "open", detail)
        for code in ("PS", "OP", "EX"):
            duty = duties[line, code]
            require(list(duty[1:4]) == [vendor, contract, package])
            due, received, fulfilled = map(day, duty[6:9])
            terms = sorted((r for (c, v, k, _), r in conditions.items()
                            if (c, v, k) == (contract, vendor, code) and day(r[5]) <= due), key=lambda r: day(r[5]))
            require(terms and terms[-1][4] == duty[5] and due)
            term = terms[-1]
            owner_needed = code == "OP" and len(terms) > 1
            missing = []
            if code == "OP":
                if not asset[1] or not asset[9] or not transfer[12] or transfer[12] <= 0:
                    missing.append("maintenance")
                if owner_needed and not transfer[13]:
                    missing.append("owner")
            if code == "EX" and not (transfer[10] and transfer[11]):
                missing.append("confirmation")
            if code == "PS" and not (row[16] and latest and latest[10] and latest[10] == asset[7]):
                missing.append("passport")
            if not received or not duty[9]:
                missing.append("receipt")
            effective = fulfilled if not missing else ""
            fields = dict(base, code=code, term=term[4], effectiveFrom=day(term[5]), criterion=term[8],
                          due=due, received=received, fulfilled=effective, recorded=fulfilled, format=term[7],
                          evidence=duty[9] or "", ownerRequired=owner_needed, missing=", ".join(missing),
                          accepted=day(row[16]) if code == "PS" else "", source="Supply / Obligations",
                          lateReceipt=bool(received and received > due), lateCompletion=bool(effective and effective > due),
                          outstanding=not effective)
            yield _record(common, "obligation", line + "-" + code, "fulfilled" if effective else "open", fields)


def _record(common, kind, key, status, fields):
    scope = dict(common, object_type=kind, object_id=key, status=status)
    values = dict(fields, id=key, status=status)
    resource(scope, values)
    return dict(scope=scope, fields=values)


def totals(rows, cutoff):
    result = dict(deliveries=0, obligations=0, lateReceipt=0, lateCompletion=0, outstanding=0,
                  overdue=0, received=0, fulfilled=0, accepted=0, deliveryReceipts=0, reviewed=0)
    cutoff = day(cutoff)
    require(cutoff)
    for item in rows:
        fields = item["fields"]
        if fields.get("source") == "Supply / Deliveries":
            result["deliveries"] += 1
            for field, key in (("received", "deliveryReceipts"), ("reviewed", "reviewed"), ("accepted", "accepted")):
                result[key] += int(bool(fields.get(field) and fields[field] <= cutoff))
        elif fields.get("source") == "Supply / Obligations" and "fulfilled" in fields:
            result["obligations"] += 1
            due = fields["due"]
            for key, late in (("received", "lateReceipt"), ("fulfilled", "lateCompletion")):
                event = fields[key]
                if event and event <= cutoff:
                    result[key] += 1
                    result[late] += int(event > due)
                elif key == "fulfilled":
                    result["outstanding"] += 1
                    result["overdue"] += int(due < cutoff)
    if result["deliveries"] and not result["obligations"]:
        result["received"] = result["deliveryReceipts"]
    return result


def dispatch(db, actor, generation, body):
    """Explicit, local destinations only. The sender cannot grant access by sending a task."""
    from .assignments import grants, allowed, project_rows
    from .assignment_inventory import digest, encode, stamp, exact
    from .store import Forbidden
    project, action = body.get("project"), body["action"]
    if action == "supply":
        allowed(body.keys() == {"project", "generation", "action", "date"})
        visible = grants(db, actor, generation, project, "track")
        needed = {"source", "due", "received", "accepted"}
        selected = {key: value for key, value in visible.items() if needed <= set(value[0])}
        allowed(selected)
        allowed(exact(body["date"]))
        rows = list(project_rows(db, selected))
        for row in rows:
            fields = row["fields"]
            allowed("reviewed" in fields if fields["source"] == "Supply / Deliveries" else "fulfilled" in fields)
        return totals(rows, body["date"])
    if action == "inbox":
        allowed(body.keys() == {"project", "generation", "action"})
        visible = grants(db, actor, generation, project, "card")
        refs = [key for key, (names, _) in visible.items() if "notice" in names]
        rows = db.execute("""SELECT m.id,m.recipient_ref,m.kind,m.sent,m.due,m.note
            FROM supply_messages m JOIN principals p ON p.person=m.recipient AND p.generation=m.epoch
            WHERE p.person=? AND m.recipient_ref IN (SELECT value FROM json_each(?)) ORDER BY m.sent""",
                          (actor, encode(refs)))
        return {"messages": [dict(id=i, ref=r, kind=k, at=t, due=d, note=n) for i,r,k,t,d,n in rows]}
    allowed(action in ("request", "notify") and body.keys() ==
            {"project", "generation", "action", "ref", "to", "due", "note"})
    ref, name, note = body["ref"], body["to"], body["note"]
    allowed(all(map(exact, (ref, name, note, body["due"]))))
    due = day(body["due"])
    targets = {"request": ("R10", "R06"), "notify": ("R05", "R08")}
    audience = db.execute("SELECT person,generation,role FROM principals JOIN users USING(name) WHERE name=?",
                          (name,)).fetchone()
    allowed(audience and audience[0] != actor and audience[2] in targets[action])
    grants(db, actor, generation, project, action, ref)
    permitted = grants(db, *audience[:2], project, "card", fields=["originRef", "notice"])
    match = [row["ref"] for row in project_rows(db, permitted) if row["fields"]["originRef"] == ref]
    if len(match) != 1:
        raise Forbidden
    key = digest([actor, generation, ref, action, name, *audience[:2], due, note])
    db.execute("INSERT OR IGNORE INTO supply_messages VALUES(?,?,?,?,?,?,?,?,?,?)",
               (key, actor, ref, audience[0], audience[1], match[0], action, stamp(), due, note))
    return {"id": key, "due": due}
