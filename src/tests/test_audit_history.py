"""Historical, incremental and approved views must be equivalent after restart."""
from contextlib import closing
import json
import sqlite3
import pytest

from server import audit_history
from server.project_hub import Conflict, Project, SCHEMA, audit, digest, encode, provision


def setup_project(folder):
    provision(folder, "Station", "North", 8768)
    config = json.loads((folder / "Hub/connection.json").read_bytes())
    return Project(folder / "Hub", config)


def sync(project, module="Audit", base=0, publish=None, seen=None):
    return project.sync(module, dict(installation=project.config["installation"], project="Station",
        scope="North", incremental=True, base=base, publish=publish, seen=seen or {}))


def edition(n):
    return dict(document="Drawing.pdf", number="D1", revision=f"R{n}", sha256=f"{n:064x}",
                publication="P", author="Engineer", at="2026-12-30T01:01:00Z", sequence=str(n))


def test_all_revisions_checkpoints_delta_and_rollback(tmp_path):
    project = setup_project(tmp_path / "test")
    first = dict(schema=SCHEMA, project="Station", events=[], editions=[edition(1)])
    # Seed the legacy layout, with no audit index and one complete snapshot.
    with closing(project.db()) as db, db:
        raw = encode(first)
        db.execute("INSERT INTO versions VALUES (1,'Audit','legacy',?,?,?)", (digest(raw), raw, raw))
    assert sync(project, publish=first)["version"] == 1
    for i in range(2, 102):
        patch = dict(append=i-1, editions=[edition(i)], events=[])
        assert sync(project, base=i-1, publish=patch)["version"] == i
        assert sync(project, base=i-1, publish=patch)["version"] == i
    with pytest.raises(Conflict):
        sync(project, base=99, publish=dict(append=99, editions=[edition(120)], events=[]))
    with pytest.raises(ValueError):
        sync(project, base=101, publish=dict(append=101, editions=[edition(1)], events=[]))
    project = Project(project.path.parent, project.config)
    with closing(project.db()) as db:
        assert db.execute("SELECT count(approved) FROM versions").fetchone() == (7,)
        for n in range(1, 102):
            record = dict(first, editions=[edition(i) for i in range(1, n+1)])
            assert audit_history.read(db, n) == record
            assert audit_history.read(db, n, True) == record
    assert project.view("")["sources"]["Audit"]["data"] == record
    for since in (1, 64, 100):
        received = sync(project, "3D", seen={"Audit": since})["incoming"]["Audit"]["data"]
        assert received == dict(append=since, editions=record["editions"][since:], events=[])
    legacy = tmp_path / "legacy.db"
    with pytest.raises(ValueError):
        audit_history.export_snapshots(project.path, legacy, "Station", "South", project.config["installation"])
    assert not legacy.exists()
    audit_history.export_snapshots(project.path, legacy, "Station", "North", project.config["installation"])
    with pytest.raises(ValueError):
        audit_history.export_snapshots(project.path, legacy, "Station", "North", project.config["installation"])
    with closing(sqlite3.connect(legacy)) as db:
        for seq, raw, approved, token in db.execute("SELECT seq,payload,approved,digest FROM versions"):
            assert digest(raw) == token
            assert json.loads(raw) == json.loads(approved) == dict(first, editions=record["editions"][:seq])
        assert db.execute("SELECT count(approved) FROM versions").fetchone() == (101,)
    with closing(project.db()) as db:
        assert db.execute("SELECT count(approved) FROM versions").fetchone() == (7,)


def test_changes_to_existing_decisions_and_atomic_rejection(tmp_path):
    project = setup_project(tmp_path / "test")
    found = dict(id="review-pdf:x", parent="", tag="001", document="Drawing.pdf", revision="01",
                 origin="mention", module="Audit", page=2, locator="", fragment="", author="A",
                 note="", at="2026-12-30T01:01:00Z", sha256="", action="found")
    other = dict(found, id="review-pdf:y", tag="002")
    packet = dict(schema=SCHEMA, project="Station", events=[found, other])
    accepted = dict(found, id="checked:review-pdf:x#ok", parent=found["id"], action="confirm")
    removed = dict(accepted, id="checked:review-pdf:x#undo", parent=accepted["id"], action="remove")
    seq = sync(project, publish=packet)["version"]
    with pytest.raises(ValueError):
        sync(project, base=seq, publish=dict(append=seq, events=[accepted, dict(removed, tag="003")], editions=[]))
    assert sync(project, "Handover")["incoming"]["Audit"]["data"]["events"] == []
    seq2 = sync(project, base=seq, publish=dict(append=seq, events=[accepted], editions=[]))["version"]
    assert sync(project, "Handover")["incoming"]["Audit"]["data"]["events"] == [found, accepted]
    sync(project, "3D", publish={"records": []})
    seq3 = sync(project, base=seq2, publish=dict(append=seq2, events=[removed], editions=[]))["version"]
    assert seq3 == seq2 + 2
    full = dict(packet, events=[found, other, accepted, removed])
    assert sync(project, "Handover", seen={"Audit": seq2})["incoming"]["Audit"]["data"] == audit(full, "Station")
    assert sync(project, "3D")["incoming"]["Audit"]["data"] == full
    with closing(project.db()) as db:
        assert audit_history.read(db, seq2, True)["events"] == [found, accepted]
        assert audit_history.read(db, seq3, True)["events"] == []


@pytest.mark.parametrize("order", ["01", "0", "1.0", "1000000000", "x", 1])
def test_invalid_engineer_order(tmp_path, order):
    project = setup_project(tmp_path / "test")
    with pytest.raises(ValueError):
        sync(project, publish=dict(schema=SCHEMA, project="Station", events=[],
                                   editions=[dict(edition(1), sequence=order)]))


@pytest.mark.parametrize("approved", [False, True])
def test_read_only_requested_checkpoint_projection(tmp_path, approved):
    project = setup_project(tmp_path / "test")
    record = dict(schema=SCHEMA, project="Station", events=[], editions=[edition(1)])
    seq = sync(project, publish=record)["version"]
    reads = []

    def observe(action, table, column, *unused):
        if action == sqlite3.SQLITE_READ and table == "versions":
            reads.append(column)
        return sqlite3.SQLITE_OK

    with closing(project.db()) as db:
        db.set_authorizer(observe)
        assert audit_history.read(db, seq, approved) == record
    assert ("approved" in reads) == approved
    assert ("payload" in reads) != approved


def test_snapshot_and_delta_keep_separate_replay_and_storage_digests(tmp_path, monkeypatch):
    project = setup_project(tmp_path / "test")
    original = audit_history.audit
    calls = []

    def observed(data, key):
        calls.append(key)
        return original(data, key)

    monkeypatch.setattr(audit_history, "audit", observed)
    # Full snapshot, patch expanded to a snapshot, full input reduced to a
    # patch, and an unchanged wire patch between checkpoints.
    entries = [edition(i) for i in range(1, 7)]
    packets = [
        dict(schema=SCHEMA, project="Station", events=[], editions=entries[:2]),
        dict(append=1, events=[], editions=entries[2:4]),
        dict(schema=SCHEMA, project="Station", events=[], editions=entries[:5]),
        dict(append=3, events=[], editions=entries[5:]),
    ]
    for base, packet in enumerate(packets):
        assert sync(project, base=base, publish=packet)["version"] == base + 1
    assert len(calls) == 3
    with closing(project.db()) as db:
        rows = db.execute("""SELECT digest,payload,replay FROM versions
                             JOIN audit_heads USING(seq) ORDER BY seq""").fetchall()
        assert len(rows) == len(packets)
        for (stored, raw, replay), packet in zip(rows, packets):
            assert stored == digest(raw)
            assert replay == digest(encode(packet))
        assert audit_history.read(db, 4)["editions"] == entries
    assert sync(project, base=3, publish=packets[-1])["version"] == 4
