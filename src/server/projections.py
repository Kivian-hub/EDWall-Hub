"""Addressed reads and revalidated asynchronous result references."""
from .assignment_inventory import READS, digest, encode, exact, stamp
from .assignments import allowed, grants, project_rows, identifier


def addressed(db, person, generation, hint):
    allowed(hint.keys() == {"version", "scope", "fields", "epoch", "action"})
    scope, names, action = hint["scope"], hint["fields"], hint["action"]
    allowed(type(hint["epoch"]) is int and 0 < hint["epoch"] == generation < 2**53)
    allowed(isinstance(scope, dict) and all(map(identifier, scope.values())))
    allowed(isinstance(names, list) and names and all(map(identifier, names)) and len(set(names)) == len(names))
    allowed(action in READS or action in ("read", "diagnose"))
    ref = digest(scope)
    project = scope.get("project")
    visible = grants(db, person, generation, project, action, ref, names)
    allowed(db.execute("SELECT 1 FROM resources WHERE ref=? AND label=?", (ref, encode(scope))).fetchone())
    if action == "count":
        return {"count": len(visible)}
    if action == "background":
        return enqueue(db, person, generation, project, ref, names)
    row = next(project_rows(db, visible))["fields"]
    if action in ("search", "filter", "suggest", "history"):
        # A scope-1 hint names one exact object and immutable revision, not a free-text query.
        return {"rows": [row]}
    if action in ("snapshot", "cache"):
        return {"fields": row, "sha256": digest(row), "epoch": generation}
    return row


def enqueue(db, person, generation, project, ref, names):
    key = digest([person, generation, project, ref, sorted(names)])
    db.execute("INSERT OR IGNORE INTO projection_jobs VALUES(?,?,?,?,?,?,?)",
               (key, person, generation, project, ref, encode(names), stamp()))
    return {"job": key}


def collect(db, actor, generation, body):
    import json
    allowed(body.keys() == {"project", "generation", "action", "job"} and exact(body["job"]))
    item = db.execute("""SELECT ref,names FROM projection_jobs
                        WHERE id=? AND person=? AND epoch=? AND project=?""",
                      (body["job"], actor, generation, body["project"])).fetchone()
    allowed(item)
    permitted = grants(db, actor, generation, body["project"], "background", item[0], json.loads(item[1]))
    return next(project_rows(db, permitted))["fields"]


def matching(rows, query, filters, *, prefix=False):
    allowed(isinstance(query, str) and len(query) <= 256 and isinstance(filters, dict))
    allowed(all(identifier(k) and isinstance(v, (str, bool, int, float)) for k,v in filters.items()))
    for row in rows:
        fields = row["fields"]
        if any(k not in fields or fields[k] != v for k, v in filters.items()):
            continue
        if not query:
            yield row
            continue
        for key, value in fields.items():
            if (str(value).casefold().startswith(query.casefold()) if prefix else str(value) == query):
                yield dict(row, match=key)
                break


def query(db, actor, generation, body):
    action = body["action"]
    if action == "collect":
        return collect(db, actor, generation, body)
    allowed(body.keys() <= {"project", "generation", "action", "query", "filters", "ref", "fields"})
    allowed(action in READS)
    if action in ("attachment", "history", "link", "card", "background"):
        allowed(exact(body.get("ref")))
    visible = grants(db, actor, generation, body.get("project"), action, body.get("ref"), body.get("fields"))
    if action == "background":
        return enqueue(db, actor, generation, body["project"], body["ref"], visible[body["ref"]][0])
    rows = matching(project_rows(db, visible), body.get("query", ""), body.get("filters", {}),
                    prefix=action == "suggest")
    if action == "count":
        return {"count": sum(1 for _ in rows)}
    if action == "suggest":
        values = []
        for row in rows:
            if "match" in row:
                word = row["fields"][row["match"]]
                if word not in values:
                    values.append(word)
            if len(values) == 8:
                break
        return {"suggestions": values}
    result = list(rows)
    if action in ("snapshot", "cache", "export"):
        return dict(project=body["project"], generation=generation, rows=result, sha256=digest(result))
    return {"rows": result}
