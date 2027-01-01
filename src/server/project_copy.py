"""Single-project cold copies. Never infer membership from directory names."""
from contextlib import closing
import hashlib
import hmac
import json
import os
from pathlib import Path
from shutil import copyfile
import sqlite3
from tempfile import TemporaryDirectory

from .project_hub import MODULES, digest, encode, name, unique


SERVICES = (*MODULES, "Hub")
FORMAT = "edwall.project-backup.v2"


def check(ok):
    if not ok:
        raise ValueError("Check the project, scope, installation and all five service folders.")


def plain(path):
    check(not path.is_symlink() and not getattr(path, "is_junction", lambda: False)())
    # Python 3.11 does not expose is_junction on Windows.
    check(not (getattr(path.lstat(), "st_file_attributes", 0) & 0x400))


def read_json(path):
    try:
        value = json.loads(path.read_bytes(), object_pairs_hook=unique)
    except (ValueError, OSError) as error:
        raise ValueError("Cannot read the private configuration or inventory.") from error
    check(isinstance(value, dict))
    return value


def entries(root, module):
    """Never traverse a junction or symlink, even on a restore."""
    for parent, folders, names in os.walk(root, onerror=fail):
        for child in folders:
            plain(Path(parent, child))
        for child in names:
            path = Path(parent, child)
            plain(path)
            check(path.is_file() and path.resolve().is_relative_to(root))
            relative = path.relative_to(root).as_posix()
            check(not any(c in relative for c in ":\\"))
            yield module + "/" + relative, path


def fail(error):
    raise error


def directory(path):
    check(isinstance(path, (str, Path)) and path)
    path = Path(path)
    check(path.is_dir())
    plain(path)
    return path.resolve(strict=True)


def inventory(folders, target):
    check(isinstance(folders, dict) and set(folders) == set(SERVICES))
    roots, separate = {}, {}
    for module, item in folders.items():
        if isinstance(item, dict):
            check(set(item) == {"data", "connection"})
            # A detached private connection directory may also hold the exchange journal.
            separate[module] = directory(item["connection"])
            item = item["data"]
        roots[module] = directory(item)
    sources = [*roots.values(), *separate.values()]
    for index, root in enumerate(sources):
        check(root != target and root not in target.parents)
        for other in sources[:index]:
            check(root != other and root not in other.parents and other not in root.parents)
    files = {}
    for module, root in roots.items():
        files.update(entries(root, module))
        if module in separate:
            check(not (root / "connection").exists())
            files.update(entries(separate[module], module + "/connection"))
    check(len({k.casefold() for k in files}) == len(files))
    return files


def inspect_db(path, module, conf):
    # immutable=1 ignores a pending WAL. Replay a stopped WAL only in a private
    # disposable copy, so the originals and hashes never change during inspection.
    wal = path.with_name(path.name + "-wal")
    if wal.is_file() and wal.stat().st_size:
        with TemporaryDirectory(prefix="hub-check-") as temp:
            copy = Path(temp) / path.name
            copyfile(path, copy)
            copyfile(wal, Path(temp) / wal.name)
            read_binding(copy, module, conf, "")
    else:
        read_binding(path, module, conf, "&immutable=1")


def read_binding(path, module, conf, options):
    """Read bindings in place without creating SQLite side files."""
    db_uri = path.as_uri() + "?mode=ro" + options
    with closing(sqlite3.connect(db_uri, uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        project, scope, installation = (conf[k] for k in ("project", "scope", "installation"))
        if path.name == "project.sqlite3":
            check(module == "Hub" and "binding" in tables)
            row = db.execute("SELECT identity FROM binding WHERE id=1").fetchone()
            check(row and json.loads(row[0]) == [installation, project, scope, conf.get("organization")])
        if path.name == "exchange.sqlite3":
            check(module in ("Standard", "Audit", "Handover") and "state" in tables)
            row = db.execute("SELECT binding FROM state WHERE id=1").fetchone()
            check(row and json.loads(row[0]) == [module, installation, project, scope])
        if module == "Audit" and "web_workspace" in tables:
            check(db.execute("SELECT project,scope FROM web_workspace").fetchall() == [(project, scope)])
        if module == "Standard" and path.name.endswith(".soma.sqlite"):
            check(db.execute("SELECT id FROM project").fetchall() == [(conf.get("standard"),)])
        if module == "Hub" and "workspace_owner" in tables:
            owner = db.execute("SELECT name FROM workspace_owner WHERE id=1").fetchone()
            check(not owner or owner[0] in (None, conf.get("organization")))
            # A single-project archive must never include grants from a second project.
            for table in ("resources", "proposals", "authorities", "saved_views", "projection_jobs"):
                if table in tables:
                    check(not db.execute(f"SELECT 1 FROM {table} WHERE project IS NOT ? LIMIT 1",
                                         (project,)).fetchone())
            check(db.execute("PRAGMA quick_check").fetchone() == ("ok",))


def identity(files, project, scope, installation):
    configs = {}
    check(name(project))
    for key, path in files.items():
        if path.name != "connection.json":
            continue
        module = key.split("/", 1)[0]
        item = read_json(path)
        check(module not in configs and item.get("module") == module and item.get("project") == project)
        if scope is None:
            scope = item.get("scope")
        if installation is None:
            installation = item.get("installation")
        check(name(scope) and name(installation))
        check(item.get("scope") == scope and item.get("installation") == installation)
        configs[module] = item
    check(set(configs) == set(SERVICES))
    proofs = configs["Hub"].get("proofs")
    check(isinstance(proofs, dict) and set(proofs) == set(MODULES))
    for module in MODULES:
        secret = configs[module].get("key")
        check(name(secret) and isinstance(proofs[module], str) and
              hmac.compare_digest(proofs[module], digest(secret)))
    for key, path in files.items():
        module = key.split("/", 1)[0]
        conf = configs[module]
        if module == "3D" and path.name == "received.json":
            binding = digest(encode([installation, scope, project, conf.get("workspace")]))
            state = read_json(path).get("data")
            check(isinstance(state, dict) and state.get("binding") == binding)
        if (path.name in ("exchange.sqlite3", "project.sqlite3", "hub.sqlite3")
                or path.name.endswith(".soma.sqlite")
                or (module == "Audit" and path.suffix in (".db", ".sqlite3", ".sqlite"))):
            try:
                inspect_db(path, module, conf)
            except sqlite3.Error as error:
                raise ValueError("Check the stopped service databases.") from error
    return dict(project=project, scope=scope, installation=installation)


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def install(target, files, hashes, manifest=None, confirm=None):
    with TemporaryDirectory(dir=target.parent, prefix=".copy-") as staging:
        temp = Path(staging) / "data"
        temp.mkdir(mode=0o700)
        for key, src in files.items():
            dest = temp / key
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            plain(src)
            copyfile(src, dest)
            check(checksum(dest) == hashes[key])
        if confirm is not None:
            confirm()
        if manifest is not None:
            (temp / "manifest.json").write_text(encode(manifest), encoding="utf8")
        check(not os.path.lexists(target))
        temp.rename(target)
    return len(files)


def preserve(target, folders, project, scope=None, installation=None):
    """Create an isolated private copy of one stopped project, including service bindings."""
    check(not os.path.lexists(target))
    target = Path(target).resolve()
    check(not target.exists())
    files = inventory(folders, target)
    binding = identity(files, project, scope, installation)
    hashes = {key: checksum(path) for key, path in files.items()}
    def confirm():
        check(inventory(folders, target) == files)
        check(all(checksum(path) == hashes[key] for key, path in files.items()))
    return install(target, files, hashes, dict(format=FORMAT, **binding, files=hashes), confirm)


def recover(source, target, project, scope=None, installation=None, *, legacy=False):
    """Older copies require explicit opt-in and independent expected identifiers."""
    check(not os.path.lexists(target))
    source, target = directory(source), Path(target).resolve()
    check(not target.exists() and source not in target.parents)
    manifest_path = source / "manifest.json"
    plain(manifest_path)
    manifest = read_json(manifest_path)
    check(manifest.get("project") == project and isinstance(manifest.get("files"), dict))
    check({p.name for p in source.iterdir()} == {*SERVICES, "manifest.json"})
    files = inventory({module: source / module for module in SERVICES}, target)
    hashes = {key: checksum(path) for key, path in files.items()}
    check(hashes == manifest["files"])
    if "format" not in manifest:
        check(legacy and name(scope) and name(installation) and set(manifest) == {"project", "files"})
    else:
        check(manifest.get("format") == FORMAT)
        check(name(manifest.get("scope")) and name(manifest.get("installation")))
        check(scope is None or scope == manifest["scope"])
        check(installation is None or installation == manifest["installation"])
        scope, installation = manifest["scope"], manifest["installation"]
    identity(files, project, scope, installation)
    return install(target, files, hashes)
