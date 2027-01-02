"""Supplier reply, coordinator review, and dual-control module availability for Hub Supply."""
import base64
import hashlib
import re

from .assignment_inventory import digest, encode, exact, stamp
from .store import Conflict, Forbidden

SCHEMA = """
CREATE TABLE IF NOT EXISTS supply_replies(
    id TEXT PRIMARY KEY, message_id TEXT NOT NULL, project TEXT NOT NULL,
    actor TEXT NOT NULL, role TEXT NOT NULL, revision TEXT NOT NULL,
    evidence TEXT NOT NULL, note TEXT NOT NULL, at TEXT NOT NULL,
    decision TEXT, reviewer TEXT, review_reason TEXT, reviewed_at TEXT);
CREATE TABLE IF NOT EXISTS supply_reply_files(
    reply_id TEXT PRIMARY KEY REFERENCES supply_replies(id), sha256 TEXT NOT NULL,
    content BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS supply_replies_by_message ON supply_replies(project,message_id);
CREATE TABLE IF NOT EXISTS module_availability(
    id TEXT PRIMARY KEY, project TEXT NOT NULL, module TEXT NOT NULL,
    requested_enabled INTEGER NOT NULL, requester TEXT NOT NULL,
    reason TEXT NOT NULL, requested_at TEXT NOT NULL,
    state TEXT NOT NULL, operator TEXT, apply_reason TEXT, applied_at TEXT);
"""

CONTRACT_MODULE = "contracts"


def _allowed(cond):
    if not cond:
        raise Forbidden


def is_module_enabled(db, project, module=CONTRACT_MODULE):
    row = db.execute(
        """SELECT requested_enabled FROM module_availability
           WHERE project=? AND module=? AND state='applied'
           ORDER BY rowid DESC LIMIT 1""",
        (project, module),
    ).fetchone()
    return True if row is None else bool(row[0])


def _participant(db, person):
    """Label only a participant of an already authorized event. Keep opaque keys for audit."""
    if not person:
        return None
    row = db.execute(
        "SELECT role, name FROM principals JOIN users USING(name) WHERE person=?", (person,)
    ).fetchone()
    if not row:
        return None
    vendor = row[1].rsplit("-", 1)[-1]
    return dict(role=row[0], vendor=vendor if row[0] == "R10" and re.fullmatch(r"V[0-9]{2}", vendor) else "")


def _module_status(db, project):
    rows = db.execute(
        """SELECT id, requested_enabled, requester, reason, requested_at,
                  state, operator, apply_reason, applied_at
           FROM module_availability WHERE project=? AND module=? ORDER BY rowid""",
        (project, CONTRACT_MODULE),
    ).fetchall()
    events = [
        dict(id=r[0], enabled=bool(r[1]), requester=r[2], reason=r[3],
             requestedAt=r[4], state=r[5], operator=r[6],
             requestedBy=_participant(db, r[2]), appliedBy=_participant(db, r[6]),
             applyReason=r[7], appliedAt=r[8])
        for r in rows
    ]
    return dict(module=CONTRACT_MODULE, enabled=is_module_enabled(db, project), events=events)


def _handle_availability(db, identity_data, body):
    from .assignments import authority
    actor, generation, role = identity_data
    project = body.get("project")
    op = body.get("op")
    _allowed(exact(project) and op in ("status", "request", "apply"))
    _allowed(role in ("R05", "R17"))
    authority(db, project, actor, role)
    if op == "status":
        _allowed(body.keys() == {"project", "generation", "action", "op"})
        return _module_status(db, project)
    if op == "request":
        _allowed(role == "R05" and body.keys() == {"project", "generation", "action", "op", "enabled", "reason"})
        _allowed(type(body["enabled"]) is bool and exact(body["reason"]))
        if is_module_enabled(db, project) == body["enabled"]:
            raise Conflict("stale_availability")
        now = stamp()
        key = digest([project, CONTRACT_MODULE, actor, generation, str(body["enabled"]), body["reason"], now])
        db.execute("""UPDATE module_availability SET state='superseded'
                      WHERE project=? AND module=? AND state='pending'""", (project, CONTRACT_MODULE))
        db.execute(
            "INSERT INTO module_availability VALUES(?,?,?,?,?,?,?,'pending',NULL,NULL,NULL)",
            (key, project, CONTRACT_MODULE, int(body["enabled"]), actor, body["reason"], now),
        )
        return dict(id=key, state="pending", requestedEnabled=body["enabled"], **_module_status(db, project))
    _allowed(role == "R17" and body.keys() == {"project", "generation", "action", "op", "id", "reason"})
    _allowed(exact(body["id"]) and exact(body["reason"]))
    row = db.execute(
        "SELECT requester, requested_enabled, state, rowid FROM module_availability WHERE id=? AND project=? AND module=?",
        (body["id"], project, CONTRACT_MODULE),
    ).fetchone()
    _allowed(row and row[0] != actor)
    # Older installations can still have multiple pending requests.
    if row[2] != "pending" or db.execute(
        "SELECT 1 FROM module_availability WHERE project=? AND module=? AND rowid>?",
        (project, CONTRACT_MODULE, row[3]),
    ).fetchone() or bool(row[1]) == is_module_enabled(db, project):
        raise Conflict("stale_availability")
    now = stamp()
    db.execute(
        "UPDATE module_availability SET state='applied', operator=?, apply_reason=?, applied_at=? WHERE id=?",
        (actor, body["reason"], now, body["id"]),
    )
    return dict(id=body["id"], state="applied", **_module_status(db, project))


def _visible_messages(db, actor, generation, role, project):
    from .assignments import grants
    visible = grants(db, actor, generation, project, "card")
    refs = list(visible.keys())
    if not refs:
        return []
    encoded = encode(refs)
    if role in ("R09", "R16"):
        rows = db.execute(
            """SELECT id, actor, source, recipient, recipient_ref, kind, sent, due, note
               FROM supply_messages
               WHERE actor=? AND source IN (SELECT value FROM json_each(?))
               ORDER BY sent, id""",
            (actor, encoded),
        ).fetchall()
    else:
        rows = db.execute(
            """SELECT id, actor, source, recipient, recipient_ref, kind, sent, due, note
               FROM supply_messages
               WHERE recipient=? AND epoch=? AND recipient_ref IN (SELECT value FROM json_each(?))
               ORDER BY sent, id""",
            (actor, generation, encoded),
        ).fetchall()
    result = []
    for mid, sender, src, recip, rref, kind, sent, due, note in rows:
        rep_rows = db.execute(
            """SELECT id, actor, role, revision, evidence, note, at,
                      decision, reviewer, review_reason, reviewed_at, f.sha256, length(f.content)
               FROM supply_replies r LEFT JOIN supply_reply_files f ON f.reply_id=r.id
               WHERE message_id=? AND project=? ORDER BY at, id""",
            (mid, project),
        ).fetchall()
        replies = [
            dict(id=x[0], actor=x[1], role=x[2], revision=x[3], evidence=x[4], note=x[5], at=x[6],
                 repliedBy=_participant(db, x[1]), reviewedBy=_participant(db, x[8]),
                 decision=x[7], reviewer=x[8], reviewReason=x[9], reviewedAt=x[10], sha256=x[11], size=x[12])
            for x in rep_rows
        ]
        result.append(dict(
            id=mid, sender=sender, sourceRef=src, recipient=recip, recipientRef=rref,
            fromParticipant=_participant(db, sender), toParticipant=_participant(db, recip),
            kind=kind, at=sent, due=due, note=note, replies=replies,
        ))
    return result


MAX_PDF = 8 * 1024 * 1024


def _attachment(name, content):
    _allowed(exact(name) and not re.search(r'[\\/:?"<>|]', name) and name.lower().endswith(".pdf"))
    _allowed(isinstance(content, str) and len(content) <= 4 * ((MAX_PDF + 2) // 3))
    try:
        raw = base64.b64decode(content, validate=True)
    except ValueError as exc:
        raise Forbidden from exc
    _allowed(len(raw) <= MAX_PDF and raw.startswith(b"%PDF-") and raw.rstrip().endswith(b"%%EOF"))
    return raw, hashlib.sha256(raw).hexdigest()


def _file(db, identity_data, body):
    from .assignments import grants
    actor, generation, role = identity_data
    _allowed(role in ("R09", "R10") and body.keys() == {"project", "generation", "action", "replyId"})
    project, rid = body["project"], body["replyId"]
    _allowed(exact(rid))
    row = db.execute("""SELECT m.actor, m.source, m.recipient, m.epoch, m.recipient_ref
                        FROM supply_replies r JOIN supply_messages m ON r.message_id=m.id
                        WHERE r.project=? AND r.id=? AND r.role='R10' AND r.actor=m.recipient""",
                     (project, rid)).fetchone()
    _allowed(row)
    if role == "R09":
        _allowed(actor == row[0])
        grants(db, actor, generation, project, "request", row[1])
    else:
        _allowed(actor == row[2] and generation == row[3])
        grants(db, actor, generation, project, "reply", row[4])
    item = db.execute("SELECT content, sha256 FROM supply_reply_files WHERE reply_id=?", (rid,)).fetchone()
    _allowed(item and hashlib.sha256(item[0]).hexdigest() == item[1])
    return item[0]


def _reply(db, identity_data, body):
    from .assignments import grants
    actor, generation, role = identity_data
    project = body.get("project")
    fields = {"project", "generation", "action", "messageId", "revision", "evidence", "note"}
    if role == "R10":
        fields.add("content")
    _allowed(role in ("R10", "R06") and body.keys() == fields)
    mid, rev, evid, note = body["messageId"], body["revision"], body["evidence"], body["note"]
    _allowed(all(map(exact, (project, mid, rev, evid, note))))
    msg = db.execute(
        "SELECT actor, recipient, epoch, recipient_ref, kind FROM supply_messages WHERE id=?",
        (mid,),
    ).fetchone()
    _allowed(msg and msg[1] == actor and msg[2] == generation and msg[4] == "request" and msg[0] != actor)
    grants(db, actor, generation, project, "card", msg[3])
    raw = checksum = None
    if role == "R10":
        grants(db, actor, generation, project, "reply", msg[3])
        raw, checksum = _attachment(evid, body["content"])
    history = db.execute("""SELECT r.revision, r.decision, f.sha256 FROM supply_replies r
                            LEFT JOIN supply_reply_files f ON r.id=f.reply_id
                            WHERE r.message_id=? AND r.project=?""", (mid, project)).fetchall()
    if any(state != "returned" or old.casefold() == rev.casefold()
           or (checksum and checksum == previous) for old, state, previous in history):
        raise Conflict("supply_revision")
    if rev.isdecimal() and any(old.isdecimal() and int(old) >= int(rev) for old, _, _ in history):
        raise Conflict("supply_revision")
    now = stamp()
    key = digest([mid, project, actor, generation, rev, evid, note, now])
    db.execute(
        "INSERT INTO supply_replies VALUES(?,?,?,?,?,?,?,?,?,NULL,NULL,NULL,NULL)",
        (key, mid, project, actor, role, rev, evid, note, now),
    )
    if raw:
        db.execute("INSERT INTO supply_reply_files VALUES(?,?,?)", (key, checksum, raw))
    return dict(id=key, messageId=mid, revision=rev, evidence=evid, note=note, at=now, sha256=checksum)


def _review(db, identity_data, body):
    from .assignments import grants
    actor, generation, role = identity_data
    project = body.get("project")
    _allowed(role == "R09" and body.keys() == {
        "project", "generation", "action", "replyId", "decision", "reason"})
    rid, dec, reason = body["replyId"], body["decision"], body["reason"]
    _allowed(exact(project) and exact(rid) and dec in ("returned", "accepted") and exact(reason))
    row = db.execute(
        """SELECT r.actor, r.decision, m.actor, m.source, r.role
           FROM supply_replies r JOIN supply_messages m ON m.id=r.message_id
           WHERE r.id=? AND r.project=?""",
        (rid, project),
    ).fetchone()
    _allowed(row and row[1] is None and row[2] == actor and row[0] != actor)
    grants(db, actor, generation, project, "request", row[3])
    if dec == "accepted" and row[4] == "R10":
        _file(db, identity_data, dict(project=project, generation=generation, action="supplyFile", replyId=rid))
    now = stamp()
    db.execute(
        "UPDATE supply_replies SET decision=?, reviewer=?, review_reason=?, reviewed_at=? WHERE id=?",
        (dec, actor, reason, now, rid),
    )
    return dict(id=rid, decision=dec, reason=reason, at=now)


def dispatch_extended(db, identity_data, body):
    actor, generation, role = identity_data
    op = body["action"]
    if op == "moduleAvailability":
        return _handle_availability(db, identity_data, body)
    project = body.get("project")
    _allowed(exact(project))
    if not is_module_enabled(db, project):
        raise Forbidden("MODULE_DISABLED")
    if op == "supplyThread":
        _allowed(body.keys() == {"project", "generation", "action"})
        _allowed(role in ("R06", "R09", "R10", "R16"))
        return dict(enabled=True, messages=_visible_messages(db, actor, generation, role, project))
    if op == "supplyReply":
        return _reply(db, identity_data, body)
    if op == "supplyFile":
        return _file(db, identity_data, body)
    if op == "supplyReview":
        return _review(db, identity_data, body)
    from .supply import dispatch
    result = dispatch(db, actor, generation, body)
    if op == "supply" and role == "R09":
        from .assignments import grants
        from .supply import day
        cutoff = day(body["date"])
        cards = grants(db, actor, generation, project, "card")
        tracked = grants(db, actor, generation, project, "track")
        required = {"source", "received", "reviewed", "accepted", "due"}
        refs = [ref for ref in tracked if ref in cards and required <= set(tracked[ref][0])]
        # Count addressed PDF revisions, not lines in the imported register or engineering replies.
        counts = db.execute("""
            SELECT count(*),
                   count(CASE WHEN r.decision='returned' AND substr(r.reviewed_at,1,10)<=? THEN 1 END),
                   count(CASE WHEN r.decision='accepted' AND substr(r.reviewed_at,1,10)<=? THEN 1 END)
              FROM supply_messages m JOIN supply_replies r ON m.id=r.message_id
              JOIN supply_reply_files f ON f.reply_id=r.id
             WHERE m.actor=? AND m.kind='request' AND r.project=? AND r.role='R10'
               AND substr(r.at,1,10)<=? AND m.source IN (SELECT value FROM json_each(?))
        """, (cutoff, cutoff, actor, project, cutoff, encode(refs))).fetchone()
        result["passports"] = dict(zip(("received", "returned", "accepted"), counts))
    return result
