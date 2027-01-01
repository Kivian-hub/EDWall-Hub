"""Private views over immutable, authorized rows. Sharing never transfers a grant."""
import json
from collections import Counter, defaultdict

from .assignment_inventory import digest, encode, exact, stamp
from .assignments import allowed, grants, identifier, project_rows
from .projections import matching
from .supply import day


# Snapshot rows repeat the same population at each observation. Event journals
# and distinct monthly deliveries remain additive across the selected window.
SNAPSHOTS = frozenset({
    "History / Snapshots", "Issues", "Quality", "DS quality", "Approved quality", "Approved issues",
    "Delivery trend", "Obligation trend", "Inspection trend", "Asset trend", "Dossiers",
    "Decisions by date", "Comment status", "Package delays", "Review trend",
})
DEADLINES = {"Queries": "response", "DS": "issued", "DS / Calendar": "issued",
             "Supply / Deliveries": "received", "Supply / V01": "received"}


def dated_fields(fields, cutoff):
    """Derive timing only from visible dates. The due date itself is inclusive."""
    event = DEADLINES.get(fields.get("source"))
    if not event or event not in fields or not fields.get("due"):
        return fields
    due = day(fields["due"])
    actual = day(fields[event])
    observed = actual if actual <= cutoff else ""
    late = int(bool(observed and observed > due))
    waiting = int(not observed and due < cutoff)
    result = dict(fields, lateReceipt=late, pendingLate=waiting, overdue=late + waiting)
    result[event] = observed
    if event == "response":
        from datetime import date
        closed = result.get("closed") or ""
        if closed > cutoff:
            closed = ""
        if "asOf" in fields and "age" in fields:
            result["age"] = (date.fromisoformat(closed or cutoff) - date.fromisoformat(fields["asOf"])).days
        for key, value in (("responseDate", observed or "—"), ("answered", int(bool(observed))),
                           ("unanswered", int(not observed)), ("closed", closed),
                           ("closedCount", int(bool(closed))), ("openCount", int(not closed))):
            if key in fields:
                result[key] = value
    elif event == "received":
        for name in ("received", "reviewed", "accepted"):
            if name in fields:
                result[name] = fields[name] if (fields[name] or "") <= cutoff else ""
                if name + "Count" in fields:
                    result[name + "Count"] = int(bool(result[name]))
    elif "issuedCount" in fields:
        result["issuedCount"] = int(bool(observed))
    return result


def dated_rows(db, scope, date):
    for row in project_rows(db, scope, cutoff=date):
        # Save and revalidate only originally granted columns, even for computed measures.
        fields = row["fields"]
        values = dated_fields(fields, date)
        yield dict(row, fields={key: values[key] for key in fields})


def statistics(fields):
    data = dict(fields)
    if set(fields) == {"event"}:
        raw = fields["event"]
        if isinstance(raw, str) and raw.startswith(("Health {", "Access {", "Incident {", "Service {", "Restore {")):
            try:
                event = json.loads(raw.split(" ", 1)[1])
            except ValueError:
                return data
            if isinstance(event, dict):
                for key in ("date", "service", "version", "minutes", "milliseconds", "downtime",
                            "backup", "sync", "outcome", "exchange"):
                    if type(event.get(key)) in (int, float, str):
                        data[key] = event[key]
                data["category"] = raw.split(" ", 1)[0]
                if "date" in data:
                    data["asOf"] = data["date"]
                    data["month"] = str(data["date"])[:7]
                if data["category"] == "Incident":
                    data["incidents"] = 1
                if "sync" in data:
                    data["failed"] = int(data["sync"] not in ("Успех", "Success"))
                for field in ("backup", "sync"):
                    if field in data:
                        data[field+"Success"] = int(data[field] in ("Успех", "Success"))
    if data.get("source") == "Supply / Deliveries":
        for key in ("received", "reviewed", "accepted"):
            if key in data:
                data[key+"Count"] = int(bool(data[key]))
        if "received" in data and "due" in data:
            data["lateReceipt"] = bool(data["received"] and data["received"] > data["due"])
    if data.get("source") == "Supply / Obligations" and "fulfilled" in data:
        data["fulfilledCount"] = int(bool(data["fulfilled"]))
    return data


RATIOS = {
    "completeness": ("filled", "applicable"),
    "validity": ("valid", "checked"),
    "unprovenRate": ("unproven", "links"),
    "linkedRate": ("withSource", "count"),
    "cleanRate": ("clean", "count"),
    "receivedRate": ("receivedCount", "count"),
    "reviewedRate": ("reviewedCount", "count"),
    "acceptedRate": ("acceptedCount", "count"),
    "returnedRate": ("returnedCount", "count"),
    "readyRate": ("ready", "count"),
    "confirmedRate": ("confirmedCount", "count"),
    "fulfilledRate": ("fulfilledCount", "count"),
    "backupRate": ("backupSuccess", "count"),
    "syncRate": ("syncSuccess", "count"),
    "useRate": ("used", "applicable"),
    "documentRate": ("documented", "count"),
    "meanAge": ("age", "count"),
    "meanResponse": ("milliseconds", "count"),
    "availability": ("downtime", "minutes"),
}


def series(item, measures):
    values = dict(item["totals"], count=item["count"])
    result = {}
    for name in measures:
        if name in RATIOS:
            a, b = RATIOS[name]
            n, d = values.get(a), values.get(b)
            if name == "availability" and n is not None and d is not None:
                n = d - n
            value = n / d if n is not None and d else None
            result[name] = dict(value=value, numerator=n, denominator=d,
                                percent=name not in ("meanAge", "meanResponse"))
        else:
            result[name] = dict(value=values.get(name), percent=False)
    return result


def summarize(rows, group, measures=(), *, latest=True):
    last = None
    if latest and not group and rows and rows[0]["fields"].get("source") in SNAPSHOTS:
        source = rows[0]["fields"]["source"]
        if all(r["fields"].get("source") == source and r["fields"].get("asOf") for r in rows):
            last = max(r["fields"]["asOf"] for r in rows)
            rows = [r for r in rows if r["fields"]["asOf"] == last]
    counts = Counter()
    totals = defaultdict(Counter)
    for row in rows:
        values = statistics(row["fields"])
        key = str(values.get(group, "—")) if group else "Total"
        counts[key] += 1
        for name in ("applicable", "filled", "checked", "valid", "lateReceipt", "lateCompletion",
                     "outstanding", "overdue", "pendingLate", "actionSet", "needsDecision", "ready", "risk", "confirmedCount", "deviations",
                     "missingCount", "receivedCount", "reviewedCount", "acceptedCount", "closedCount",
                     "returnedCount", "fulfilledCount", "incidents", "minutes", "milliseconds", "downtime",
                     "links", "tagCount", "equipmentCount", "properties", "documents", "age",
                     "syncSuccess", "backupSuccess", "withSource", "unconfirmed", "openCount",
                     "criticalOpen", "unproven", "corrections", "repeated", "closedOnTime",
                     "answered", "unanswered", "clean", "documented", "used", "issuedCount", "planned", "inspected",
                     "notInspected", "missingAssets", "resolved", "newCount", "affected", "exceptions",
                     "openAtCut", "unknownDue", "failed", "closedAtCut", "acceptedToDate", "plannedToDate"):
            if isinstance(values.get(name), (int, float)):
                totals[key][name] += values[name]
    result = []
    cumulative = 0
    ordered = counts.most_common()
    if group in ("asOf", "periodPackage", "responseDate", "month", "date", "revision", "due", "issued", "decisionDate", "age", "period"):
        ordered.sort(key=lambda v: (v[0] in ("", "—"), int(v[0]) if group == "age" and v[0].isdigit() else 0,
                                    v[0]))
    for name, count in ordered:
        cumulative += count
        sums = totals[name]
        result.append(dict(group=name, count=count, totals=dict(sums), fraction=count / len(rows),
                           cumulative=cumulative / len(rows),
                           rates={key: sums[key]/count for key in (
                               "backupSuccess", "syncSuccess", "receivedCount", "reviewedCount",
                               "acceptedCount", "returnedCount", "confirmedCount", "ready", "fulfilledCount",
                               "withSource", "lateReceipt", "lateCompletion") if key in sums},
                           availability=1 - sums["downtime"]/sums["minutes"] if sums["minutes"] else None,
                           meanResponse=sums["milliseconds"]/count if "milliseconds" in sums else None,
                           completeness=sums["filled"]/sums["applicable"] if "filled" in sums and sums["applicable"] else None,
                           validity=sums["valid"]/sums["checked"] if "valid" in sums and sums["checked"] else None))
    if last:
        result[0]["asOf"] = last
    if measures:
        for item in result:
            item["series"] = series(item, measures)
    for item in result:
        # Durations have a meaningful average, never a sum across unrelated issues.
        age = item["totals"].pop("age", None)
        if age is not None:
            item["meanAge"] = age / item["count"]
    return result


def summarize_view(rows, spec, period=None):
    """Keep a breakdown and its headline on the same population.

    Only a time series intentionally shows older periods next to a latest-cut total.
    A period selection always narrows the original pinned records.
    """
    group = spec["group"]
    measures = spec.get("measures", ())
    if not rows:
        allowed(period is None)
        return dict(rows=[], groups=[], sha256=digest([]), overall=dict(group="Total", count=0, fraction=0,
                    totals={}, rates={}, completeness=None, validity=None, availability=None, meanResponse=None))
    source = rows[0]["fields"].get("source")
    periods = []
    if source in SNAPSHOTS and all(
            r["fields"].get("source") == source and r["fields"].get("asOf") for r in rows):
        periods = sorted({r["fields"]["asOf"] for r in rows})
    if period is not None:
        allowed(isinstance(period, str) and period in periods)
        rows = [row for row in rows if row["fields"]["asOf"] == period]
    timeline = group in ("asOf", "periodPackage")
    overall = summarize(rows, None, measures, latest=timeline)[0]
    payload = dict(rows=rows, groups=summarize(rows, group, measures),
                   overall=overall, sha256=digest(rows))
    if len(periods) > 1:
        payload.update(periods=periods, period=period)
        if period:
            overall["asOf"] = period
        elif not timeline:
            overall["interval"] = [periods[0], periods[-1]]
    return payload


def select(db, person, epoch, role, project, operation, spec, proposal):
    permission = "diagnose" if role == "R17" else operation
    if proposal:
        scope = {ref: (json.loads(names), proposal) for ref, names in db.execute(
            "SELECT ref,fields FROM permissions WHERE proposal=? AND action=?", (proposal, permission))}
    else:
        scope = {ref: (json.loads(names), grant) for ref, names, grant in db.execute("""
            SELECT g.ref,g.fields,p.id FROM permissions g JOIN proposals p ON p.id=g.proposal
            JOIN analytics_rights a ON a.proposal=p.id WHERE p.project=? AND p.person=?
            AND p.generation=? AND p.state='active' AND a.kind=? AND g.action=? ORDER BY p.id""",
            (project, person, epoch, spec["kind"], permission))}
    allowed(scope)
    filters = dict(spec["filters"]) if isinstance(spec["filters"], dict) else None
    allowed(filters is not None)
    technical = {}
    if role == "R17":
        for key in ("category", "service", "version", "month", "date", "sync", "backup", "outcome", "exchange"):
            if key in filters:
                technical[key] = filters.pop(key)
    rows = matching(dated_rows(db, scope, spec["date"]), spec["query"], filters)
    result = []
    for row in rows:
        values = statistics(row["fields"])
        if any(values.get(k) != v for k, v in technical.items()):
            continue
        if not values.get("asOf") or values["asOf"] <= spec["date"]:
            result.append(row)
    return result


def issue(db, proposal, publisher):
    person, epoch, project, raw = db.execute(
        "SELECT person,generation,project,spec FROM proposals WHERE id=? AND state='active'", (proposal,)).fetchone()
    item = json.loads(raw)
    for spec in item.get("reports", []):
        view = save(db, person, epoch, item["role"], project, {"spec": spec}, proposal)
        db.execute("INSERT INTO issued_views VALUES(?,?,?)", (view["id"], proposal, publisher))


def save(db, person, epoch, role, project, body, proposal=None):
    spec = body.get("spec")
    allowed(isinstance(spec, dict) and spec.keys() - {"measures", "visual"} == {"name", "kind", "query", "filters", "group", "date"})
    allowed(spec.get("visual", "default") in ("default", "heatmap", "spatial"))
    allowed(exact(spec["name"]) and spec["kind"] in ("report", "view", "chart"))
    allowed(identifier(spec["group"]) and exact(spec["date"]) and day(spec["date"]) == spec["date"])
    rows = select(db, person, epoch, role, project, "snapshot", spec, proposal)
    matches = len(rows)
    if not rows and role == "R12" and spec["kind"] == "report" and not spec["query"] and "measures" not in spec:
        # Empty exception lists still pin their authorized denominator and must survive revocation checks.
        filters = spec["filters"]
        allowed(filters.get("source") == "Site / Inspection" and identifier(filters.get("module")))
        basis = {"source": filters["source"], "module": filters["module"]}
        allowed(filters in (dict(basis, documentGap=1), dict(basis, confirmedCount=0)))
        rows = select(db, person, epoch, role, project, "snapshot", dict(spec, filters=basis), proposal)
        allowed(all(filters.keys() <= r["fields"].keys() for r in rows))
    allowed(rows and any(spec["group"] in statistics(r["fields"]) for r in rows))
    if "measures" in spec:
        names = spec["measures"]
        allowed(isinstance(names, list) and 1 <= len(names) <= 4 and all(map(identifier, names))
                and len(names) == len(set(names)))
        overview = summarize(rows, None, names)[0]
        allowed(all(name == "count" or name == "meanAge" and "meanAge" in overview or name in overview["totals"] or
                    (name in RATIOS and RATIOS[name][0] in overview["totals"] and
                     RATIOS[name][1] in {"count", *overview["totals"]}) for name in names))
    if spec.get("visual") == "spatial":
        allowed(any("geometry" in row["fields"] for row in rows))
    if spec.get("visual") == "heatmap":
        allowed(bool(spec.get("measures")))
    pins = {r["ref"]: sorted(r["fields"]) for r in rows}
    key = digest([person, epoch, project, spec, pins, proposal])
    db.execute("INSERT OR IGNORE INTO saved_views VALUES(?,?,?,?,?,?,?)",
               (key, project, person, epoch, encode(spec), encode(pins), stamp()))
    return {"id": key, "count": matches}


def entitled(db, person, epoch, project, role, operation, pins):
    # Select one complete grant per reference and never fill missing columns from another.
    permission = "diagnose" if role == "R17" else operation
    rights = grants(db, person, epoch, project, permission)
    result = {}
    for ref, names in pins.items():
        allowed(ref in rights)
        if not set(names) <= set(rights[ref][0]):
            selected = grants(db, person, epoch, project, permission, ref, names)
            result.update(selected)
        else:
            result[ref] = (names, rights[ref][1])
    return result


def command(db, identity, body):
    person, epoch, role = identity
    project, action = body.get("project"), body["action"]
    allowed(identifier(project))
    base = {"action", "generation", "project"}
    extra = {"saveView": {"spec"}, "views": set(), "viewSource": {"id", "ref"}, "shareView": {"recipients", "id"}}
    extra["checkShare"] = extra["shareView"]
    if action in ("openView", "exportView") and "period" in body:
        allowed(exact(body["period"]))
        base.add("period")
    allowed(body.keys() == base | extra.get(action, {"id"}))
    if action == "saveView":
        return save(db, person, epoch, role, project, body)
    if action == "views":
        visible = db.execute("""SELECT v.id,v.spec,v.created,
          EXISTS(SELECT 1 FROM issued_views i WHERE i.view=v.id) OR v.owner<>? FROM saved_views v
          JOIN principals p ON p.person=v.owner AND p.generation=v.epoch
          WHERE v.project=? AND ((v.owner=? AND v.epoch=?) OR EXISTS
          (SELECT 1 FROM distribution d WHERE d.view=v.id AND d.person=? AND d.epoch=?))
          ORDER BY v.rowid DESC""", (person, project, person, epoch, person, epoch))
        rights = db.execute("""SELECT DISTINCT a.kind FROM analytics_rights a JOIN proposals p
            ON a.proposal=p.id WHERE person=? AND generation=? AND project=? AND state='active'""",
                            (person, epoch, project))
        return {"create": sorted(v[0] for v in rights),
                "views": [dict(id=key, name=json.loads(spec)["name"], created=created, issued=bool(issued))
                          for key, spec, created, issued in visible]}
    key = body.get("id")
    allowed(identifier(key))
    item = db.execute("""SELECT v.owner,v.epoch,v.spec,v.pins,v.created,u.role FROM saved_views v
          JOIN principals p ON p.person=v.owner AND p.generation=v.epoch JOIN users u ON u.name=p.name
          WHERE v.id=? AND v.project=? AND (v.owner=? OR EXISTS
          (SELECT 1 FROM distribution d WHERE d.view=v.id AND d.person=? AND d.epoch=?))""",
                      (key, project, person, person, epoch)).fetchone()
    allowed(item)
    owner, version, raw, columns, created, owner_role = item
    pins, spec = json.loads(columns), json.loads(raw)
    entitled(db, owner, version, project, owner_role, "snapshot", pins)
    issued = db.execute("SELECT publisher FROM issued_views WHERE view=?", (key,)).fetchone()
    if action == "viewSource":
        ref = body["ref"]
        allowed(identifier(ref) and ref in pins and role != "R17")
        selected = {ref: pins[ref]}
        entitled(db, person, epoch, project, role, "snapshot", selected)
        entitled(db, owner, version, project, owner_role, "link", selected)
        rights = entitled(db, person, epoch, project, role, "link", selected)
        result_rows = list(dated_rows(db, rights, spec["date"]))
        if role == "R12" and spec["filters"].get("source") == "Site / Inspection":
            allowed(list(matching(result_rows, spec["query"], spec["filters"])))
        return {"rows": result_rows}
    if action in ("shareView","checkShare"):
        allowed(not issued)
        names = body.get("recipients")
        allowed(person == owner and role == "R05" and isinstance(names, list) and 0 < len(names) <= 32
                and all(map(identifier, names)) and len(names) == len(set(names)))
        entitled(db, owner, version, project, role, "distribute", pins)
        for name in names:
            target = db.execute("SELECT person,generation,role FROM principals JOIN users USING(name) WHERE name=?",
                                (name,)).fetchone()
            allowed(target and target[0] != owner and target[2] != "R17")
            entitled(db, target[0], target[1], project, target[2], "snapshot", pins)
            if action == "checkShare":
                continue
            db.execute("INSERT OR IGNORE INTO distribution VALUES(?,?,?,?)", (key, target[0], target[1], stamp()))
        return {"id": key, "recipients": names}
    allowed(action in ("openView", "exportView", "brief"))
    if action != "openView":
        entitled(db, owner, version, project, owner_role, "export", pins)
    rights = entitled(db, person, epoch, project, role, "snapshot" if action == "openView" else "export", pins)
    rows = list(dated_rows(db, rights, spec["date"]))
    checked = len(rows)
    if role == "R12" and spec["filters"].get("source") == "Site / Inspection":
        rows = list(matching(rows, spec["query"], spec["filters"]))
    result = dict(id=key, project=project, spec=spec, created=created,
                  **summarize_view(rows, spec, body.get("period")))
    if not rows:
        result["checked"] = checked
    if issued:
        result["publisher"] = issued[0]
    if action == "brief" and role in ("R05", "R08") and rows and all(
            r["fields"].get("source") == "Audit / DS" for r in rows):
        allowed(issued and spec["group"] == "registry" and spec["measures"] == ["confirmedCount"])
        entitled(db, person, epoch, project, role, "link", pins)
        result["deliverySummary"] = True
        return result
    if action == "brief":
        import base64
        import hashlib
        previews = {r["ref"]: ["modelPreview"] for r in rows if "modelPreview" in r["fields"]}
        hashes = {r["fields"]["modelPreview"] for r in rows if r["ref"] in previews}
        allowed(len(hashes) == 1)
        entitled(db, person, epoch, project, role, "attachment", previews)
        entitled(db, owner, version, project, owner_role, "attachment", previews)
        pin = hashes.pop()
        image = db.execute("SELECT data FROM previews WHERE checksum=?", (pin,)).fetchone()
        allowed(image and hashlib.sha256(image[0]).hexdigest() == pin)
        result["image"] = base64.b64encode(image[0]).decode("ascii")
    if person == owner:
        result["distribution"] = [dict(to=r[0], at=r[1]) for r in db.execute(
            """SELECT p.name,d.at FROM distribution d JOIN principals p ON p.person=d.person
               WHERE d.view=? ORDER BY d.rowid""", (key,))]
    return result
