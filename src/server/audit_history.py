"""Append-only Audit history, with geometric checkpoints and indexed parent lookup.

Old snapshots remain readable. The first write after an upgrade indexes the last
snapshot, in the same transaction as the first new entry. Projections are always
derived from the requested version; approvals can subsequently be withdrawn.
"""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sqlite3

from .document_editions import edition_key
from .project_hub import Conflict, audit, digest, encode, require, validate, validate_editions


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS audit_heads(
        seq INTEGER PRIMARY KEY, checkpoint INTEGER NOT NULL, checkpoint_size INTEGER NOT NULL,
        events INTEGER NOT NULL, editions INTEGER NOT NULL, replay TEXT NOT NULL)""")
    db.execute("CREATE TABLE IF NOT EXISTS audit_events(id TEXT PRIMARY KEY, body TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS audit_editions(id TEXT PRIMARY KEY)")


def _head(db, seq):
    return db.execute("""SELECT checkpoint,checkpoint_size,events,editions,replay
                         FROM audit_heads WHERE seq=?""", (seq,)).fetchone()


def _extend(state, delta):
    for kind in ("events", "editions"):
        if delta[kind]:
            state.setdefault(kind, []).extend(delta[kind])
    return state


def _replay(db, state, last, seq):
    """Apply only a contiguous chain, for both full reads and incremental deliveries."""
    for key, raw in db.execute("""SELECT seq,payload FROM versions
            WHERE source='Audit' AND seq>? AND seq<=? ORDER BY seq""", (last, seq)):
        change = json.loads(raw)
        require(change["append"] == last)
        _extend(state, change)
        last = key
    require(last == seq)


def read(db, seq, approved=False):
    """Reconstruct one committed version, including legacy rows without an index."""
    head = _head(db, seq)
    checkpoint = head[0] if head else seq
    # A checkpoint can contain two large JSON projections. Read only the one
    # needed here. Deltas must always replay against the full checkpoint.
    direct = approved and checkpoint == seq
    column = "approved" if direct else "payload"
    row = db.execute(f"SELECT {column} FROM versions WHERE source='Audit' AND seq=?",
                     (checkpoint,)).fetchone()
    require(row)
    state = json.loads(row[0])
    if direct:
        return state
    if checkpoint != seq:
        _replay(db, state, checkpoint, seq)
    if head:
        require(len(state["events"]) == head[2] and len(state.get("editions", [])) == head[3])
    return audit(state, state["project"]) if approved else state


def _difference(previous, state, base):
    result = {"append": base}
    for kind in ("events", "editions"):
        old, new = previous.get(kind, []), state.get(kind, [])
        if old != new[:len(old)]:
            return None
        result[kind] = new[len(old):]
    return result


def receive(db, seq, since, approved):
    """Raw readers can skip the checkpoint if they have an ancestor. Never do that
    for Handover: acceptance changes can remove or reorder previously visible links.
    """
    if since and not approved:
        head = _head(db, seq)
        if head and since >= head[0]:
            patch = {"append": since, "events": [], "editions": []}
            _replay(db, patch, since, seq)
            return patch
    state = read(db, seq, approved)
    if since:
        return _difference(read(db, since, approved), state, since) or state
    return state


class _Parents:
    def __init__(self, db):
        self.db = db

    def get(self, key):
        row = self.db.execute("SELECT body FROM audit_events WHERE id=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None


def _index(db, data):
    parents = _Parents(db)
    try:
        for row in data["events"]:
            validate(row, parents)
            require(row["module"] == "Audit" and (row["parent"] or not row["id"].startswith("pdf:")))
            db.execute("INSERT INTO audit_events VALUES(?,?)", (row["id"], encode(row)))
        if data.get("editions"):
            db.executemany("INSERT INTO audit_editions VALUES(?)",
                           ((encode(edition_key(item)),) for item in data.get("editions", [])))
    except sqlite3.IntegrityError:
        raise ValueError("Duplicate Audit entry.") from None


def _seed(db, seq):
    head = _head(db, seq)
    if head:
        return head
    state = read(db, seq)
    _index(db, state)
    events, editions = len(state["events"]), len(state.get("editions", []))
    head = (seq, events + editions, events, editions, "")
    db.execute("INSERT INTO audit_heads VALUES(?,?,?,?,?,?)", (seq, *head))
    return head


def publish(db, project, data, base, seq, recorded):
    """Called under BEGIN IMMEDIATE. Retry checks must precede any index writes."""
    require(isinstance(data, dict))
    patch = "append" in data
    if patch:
        require(data.keys() == {"append", "events", "editions"})
        require(type(data["append"]) is int and data["append"] == base)
        require(isinstance(data["events"], list))
        validate_editions(data["editions"])
        if not seq:
            raise Conflict()
    else:
        approved = audit(data, project)
    raw = encode(data)
    token = digest(raw)
    head = _seed(db, seq) if seq else (0, 0, 0, 0, "")
    checkpoint, size, events, editions, previous = head
    if seq and previous == token:
        return seq
    if patch:
        if base != seq:
            raise Conflict()
        change = data
    elif seq:
        change = _difference(read(db, seq), data, seq)
        if change is None:
            raise Conflict()
    else:
        change = data
    if seq and not (change["events"] or change.get("editions")):
        return seq
    if base != seq:
        raise Conflict()
    events += len(change["events"])
    editions += len(change.get("editions", []))
    require(events <= 150000 and editions <= 150000)
    _index(db, change)
    # Total rows over all new snapshots are bounded by twice the latest row count.
    snapshot = not seq or events + editions >= 2 * size
    # Replay uses the submitted digest. Storage may use a different representation.
    stored_digest = token
    accepted = None
    if snapshot:
        if patch:
            state = _extend(read(db, seq), change)
            raw = encode(state)
            stored_digest = digest(raw)
            approved = audit(state, project)
        accepted = encode(approved)
    elif not patch:
        raw = encode(change)
        stored_digest = digest(raw)
    version = db.execute("""INSERT INTO versions(source,recorded,digest,payload,approved)
        VALUES('Audit',?,?,?,?)""", (recorded, stored_digest, raw, accepted)).lastrowid
    if snapshot:
        checkpoint, size = version, events + editions
    db.execute("INSERT INTO audit_heads VALUES(?,?,?,?,?,?)",
               (version, checkpoint, size, events, editions, token))
    return version


def export_snapshots(source, dest, project, scope, installation):
    """Create a separate database readable by the pre-delta server. Leave source intact."""
    source, dest = Path(source).resolve(strict=True), Path(dest)
    require(source.is_file() and not dest.exists() and not dest.is_symlink())
    with TemporaryDirectory(dir=dest.parent, prefix=".history-") as temp:
        copy = Path(temp) / "project.sqlite3"
        _write_snapshots(source, copy, project, scope, installation)
        require(not dest.exists() and not dest.is_symlink())
        copy.rename(dest)


def _write_snapshots(source, dest, project, scope, installation):
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        binding = json.loads(src.execute("SELECT identity FROM binding WHERE id=1").fetchone()[0])
        require(binding[:3] == [installation, project, scope])
        with dest.open("xb"):
            pass
        with closing(sqlite3.connect(dest)) as target:
            src.backup(target)
            with target:
                initialize(target)
                ids = target.execute("SELECT seq FROM audit_heads WHERE seq!=checkpoint ORDER BY seq DESC").fetchall()
                # Walking backwards keeps every required parent in its delta format.
                for seq, in ids:
                    state = read(target, seq)
                    raw = encode(state)
                    target.execute("UPDATE versions SET payload=?,approved=?,digest=? WHERE seq=?",
                                   (raw, encode(audit(state, project)), digest(raw), seq))
                target.execute("DROP TABLE audit_heads")
                target.execute("DROP TABLE audit_events")
                target.execute("DROP TABLE audit_editions")
            require(target.execute("PRAGMA integrity_check").fetchone() == ("ok",))
