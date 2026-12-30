"""Full backups require one service root per project, including detached connections."""
import hashlib
import json
import sqlite3
from contextlib import closing
import pytest

from server.project_hub import MODULES, Project, preserve, provision, recover


def setup_project(folder, scope="North"):
    provision(folder, "Station", scope, 8768)
    return {module: folder / module for module in (*MODULES, "Hub")}


def config(path):
    return json.loads((path / "connection.json").read_bytes())


@pytest.mark.parametrize("scope", ["North", "South"])
@pytest.mark.parametrize("module", [*MODULES, "Hub"])
def test_rejects_similarly_named_roots_before_writing(tmp_path, module, scope):
    roots = setup_project(tmp_path / "first")
    other = setup_project(tmp_path / "second", scope)
    roots[module] = other[module]
    with pytest.raises(ValueError):
        preserve(tmp_path / "result", roots, "Station")
    assert not (tmp_path / "result").exists()


def test_missing_root_and_wrong_connection(tmp_path):
    roots = setup_project(tmp_path / "first")
    other = setup_project(tmp_path / "second")
    out = tmp_path / "copy"
    with pytest.raises(ValueError):
        preserve(out, {k: v for k, v in roots.items() if k != "Standard"}, "Station")
    with pytest.raises(ValueError):
        preserve(out, roots, "Station", "South")
    with pytest.raises(ValueError):
        preserve(out, roots, "Station", "North", config(other["Hub"])["installation"])
    target = roots["Audit"] / "connection.json"
    forged = dict(config(roots["Audit"]), key=config(other["Audit"])["key"])
    target.write_text(json.dumps(forged))
    with pytest.raises(ValueError):
        preserve(out, roots, "Station")
    target.unlink()
    with pytest.raises(ValueError):
        preserve(out, roots, "Station")
    assert not out.exists()


def test_detached_journals_and_checked_legacy_copy(tmp_path):
    connections = setup_project(tmp_path / "sources")
    hub = Project(connections["Hub"], config(connections["Hub"]))
    installation = hub.config["installation"]
    data = tmp_path / "drawings"
    data.mkdir()
    (data / "file.pdf").write_bytes(b"Training document")
    roots = dict(connections, Audit=dict(data=data, connection=connections["Audit"]))
    backup = tmp_path / "backup"
    count = preserve(backup, roots, "Station", "North", installation)
    manifest = backup / "manifest.json"
    info = json.loads(manifest.read_bytes())
    assert info["scope"] == "North" and info["installation"] == installation
    assert info["format"] == "edwall.project-backup.v2"
    assert "proofs" not in info and config(connections["Audit"])["key"] not in manifest.read_text()
    recovered = tmp_path / "restored"
    for scope, expected in (("South", installation), ("North", "another")):
        with pytest.raises(ValueError):
            recover(backup, recovered, "Station", scope, expected)
        assert not recovered.exists()
    assert recover(backup, recovered, "Station", "North", installation) == count
    assert (recovered / "Audit/file.pdf").read_bytes() == b"Training document"
    assert config(recovered / "Audit/connection") == config(connections["Audit"])
    assert Project(recovered / "Hub", config(recovered / "Hub")).view("")["revision"] == 0
    with pytest.raises(ValueError):
        recover(backup, recovered, "Station")
    manifest.write_text(json.dumps(dict(project=info["project"], files=info["files"])))
    old = tmp_path / "legacy"
    with pytest.raises(ValueError):
        recover(backup, old, "Station", "North", installation)
    with pytest.raises(ValueError):
        recover(backup, old, "Station", "North", legacy=True)
    assert not old.exists()
    assert recover(backup, old, "Station", "North", installation, legacy=True) == count


@pytest.mark.parametrize("kind", ["Audit", "Hub", "3D", "Handover"])
def test_rejects_foreign_service_state(tmp_path, kind):
    roots = setup_project(tmp_path / "first")
    other = setup_project(tmp_path / "second")
    if kind == "Hub":
        project = Project(other["Hub"], config(other["Hub"]))
        (roots["Hub"] / "project.sqlite3").write_bytes(project.path.read_bytes())
    if kind == "Audit":
        with closing(sqlite3.connect(roots["Audit"] / "workspace.db")) as db, db:
            db.execute("CREATE TABLE web_workspace(project,scope)")
            db.execute("INSERT INTO web_workspace VALUES ('Station','South')")
    if kind == "Handover":
        with closing(sqlite3.connect(roots["Handover"] / "exchange.sqlite3")) as db, db:
            db.execute("CREATE TABLE state(id,binding)")
            db.execute("INSERT INTO state VALUES(1,'[]')")
    if kind == "3D":
        (roots["3D"] / "received.json").write_text(json.dumps(dict(data=dict(binding="other"))))
    with pytest.raises(ValueError):
        preserve(tmp_path / "copy", roots, "Station")
    assert not (tmp_path / "copy").exists()


def test_recovery_verifies_files_and_binding_even_with_recalculated_hash(tmp_path):
    roots = setup_project(tmp_path / "first")
    backup = tmp_path / "copy"
    dest = tmp_path / "restore"
    preserve(backup, roots, "Station")
    path = backup / "Hub/connection.json"
    path.write_text(json.dumps(dict(config(roots["Hub"]), scope="Other")))
    with pytest.raises(ValueError):
        recover(backup, dest, "Station")
    manifest = backup / "manifest.json"
    data = json.loads(manifest.read_bytes())
    data["files"]["Hub/connection.json"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        recover(backup, dest, "Station")
    assert not dest.exists()



def test_pending_wal_is_checked_without_altering_originals(tmp_path):
    roots = setup_project(tmp_path / "first")
    original = tmp_path / "isolated.db"
    with closing(sqlite3.connect(original)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE web_workspace(project,scope)")
        db.execute("INSERT INTO web_workspace VALUES ('Station','North')")
        db.commit()
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.execute("UPDATE web_workspace SET scope='South'")
        db.commit()
        for suffix in ("", "-wal"):
            (roots["Audit"] / ("case.db" + suffix)).write_bytes(
                original.with_name(original.name + suffix).read_bytes())
    before = {p.name: p.read_bytes() for p in roots["Audit"].iterdir()}
    with pytest.raises(ValueError):
        preserve(tmp_path / "out", roots, "Station", "North")
    assert not (tmp_path / "out").exists()
    assert before == {p.name: p.read_bytes() for p in roots["Audit"].iterdir()}


def test_manifest_cannot_restore_a_partial_set(tmp_path):
    roots = setup_project(tmp_path / "first")
    backup = tmp_path / "copy"
    preserve(backup, roots, "Station")
    extra = backup / "Handover/unrecorded"
    extra.write_bytes(b"forgotten")
    with pytest.raises(ValueError):
        recover(backup, tmp_path / "out", "Station")
    assert not (tmp_path / "out").exists()
