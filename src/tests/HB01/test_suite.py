"""Offline suite assembly uses only the selected, hash-pinned module archives."""
from hashlib import sha256
import json
from zipfile import ZipFile, ZipInfo

import pytest

from portable import suite


def module(tmp_path, name="Audit", extra=None, entry=None):
    archive = tmp_path / (name + ".zip")
    entry = entry or name + " Portable.html"
    with ZipFile(archive, "w") as package:
        package.writestr(entry, b"<title>synthetic module</title>")
        package.writestr("LICENSE", b"sample license")
        package.writestr("NOTICE", b"sample attribution")
        if extra:
            # Bypass the Windows writer's separator conversion to test raw member names.
            entry_info = ZipInfo(extra)
            entry_info.filename = extra
            package.writestr(entry_info, b"extra")
    return archive, dict(zip=archive.name, entry=entry, version="1.2.3", preferences=True,
                         sha256=sha256(archive.read_bytes()).hexdigest())


def test_pins_cover_the_four_portable_applications():
    assert set(suite.PINS) == set(suite.MODULES)
    for name, pin in suite.PINS.items():
        assert len(bytes.fromhex(pin["sha256"])) == 32
        assert pin["zip"].endswith(".zip") and name in pin["zip"]
        assert pin["entry"].endswith(".html") and name in pin["entry"]
        assert pin["version"] in pin["zip"] and type(pin["preferences"]) is bool


def test_selection_is_repeatable_and_preserves_module_content(tmp_path, monkeypatch):
    for name in ("Audit", "Handover"):
        _, pin = module(tmp_path, name, entry=suite.PINS[name]["entry"])
        pin["version"] = suite.PINS[name]["version"]
        monkeypatch.setitem(suite.PINS, name, pin)
    dest = tmp_path / "suite.zip"
    names = ("Handover", "Audit")
    digest = suite.build(tmp_path, dest, names)
    assert suite.build(tmp_path, tmp_path / "again.zip", names[::-1]) == digest
    with pytest.raises(FileExistsError):
        suite.build(tmp_path, dest, names)
    with ZipFile(dest) as zipped:
        assert zipped.testzip() is None
        files = {p.split("/", 1)[1]: zipped.read(p) for p in zipped.namelist()}
    assert set(json.loads(files["applications.json"])) == set(names)
    for name in names:
        with ZipFile(tmp_path / (name + ".zip")) as original:
            for path in original.namelist():
                assert files[f"Apps/{name}/{path}"] == original.read(path)
    assert not any(path.startswith("Apps/Standard/") for path in files)
    audit = "Apps/Audit/" + suite.PINS["Audit"]["entry"]
    assert audit.encode() in files["EDWall.html"]
    assert sha256(files[audit]).hexdigest().encode() in files["EDWall.html"]
    assert sha256(files["Audit.html"]).hexdigest().encode() not in files["EDWall.html"]
    assert files["Audit.html"] != files[audit]
    assert (tmp_path / audit).parent.joinpath("../../Handover/Handover.html").resolve() == (
        tmp_path / "Apps/Handover" / suite.PINS["Handover"]["entry"]
    ).resolve()
    inventory = files.pop("FILES.sha256").decode().splitlines()
    assert inventory == [f"{sha256(b).hexdigest()}  {name}" for name, b in sorted(files.items())]


@pytest.mark.parametrize("extra", ["../outside", "notice", "C:/foreign", "data\\foreign", "/absolute"])
def test_unsafe_or_colliding_archive_names_are_refused(tmp_path, extra):
    archive, pin = module(tmp_path, extra=extra)
    with pytest.raises(ValueError, match="Invalid or duplicate"):
        suite.read_module(archive, pin)


def test_wrong_hash_missing_entry_and_missing_archive_leave_no_output(tmp_path, monkeypatch):
    archive, pin = module(tmp_path)
    with pytest.raises(ValueError, match="Missing Portable entry"):
        suite.read_module(archive, dict(pin, entry="missing.html"))
    monkeypatch.setitem(suite.PINS, "Audit", pin)
    dest = tmp_path / "output.zip"
    archive.write_bytes(b"different")
    with pytest.raises(ValueError, match="SHA-256"):
        suite.build(tmp_path, dest, ["Audit"])
    with pytest.raises(FileNotFoundError):
        suite.build(tmp_path, dest, ["Handover"])
    assert not dest.exists()


@pytest.mark.parametrize("pair", [("Standard", "3D"), ("3D", "Audit"), ("Audit", "Handover")])
@pytest.mark.parametrize("index", [0, 1])
def test_sender_and_receiver_locations_are_checked_for_installed_peers(tmp_path, monkeypatch, pair, index):
    moved = pair[index]
    for name in pair:
        pin = suite.PINS[name]
        entry = ("relocated/" if name == moved else "") + pin["entry"]
        _, updated = module(tmp_path, name, entry=entry)
        monkeypatch.setitem(suite.PINS, name, dict(updated, version=pin["version"]))
    with pytest.raises(ValueError, match="direct transfer"):
        suite.assemble(tmp_path, pair)
    if moved == "Handover":  # Hub is present even with one installed application.
        with pytest.raises(ValueError, match="to Hub"):
            suite.assemble(tmp_path, [moved])
        return
    single = suite.assemble(tmp_path, [moved])
    assert set(json.loads(single["applications.json"])) == {moved}


def test_complete_suite_resolves_all_released_relative_targets(tmp_path, monkeypatch):
    for name, pin in suite.PINS.items():
        _, updated = module(tmp_path, name, entry=pin["entry"])
        monkeypatch.setitem(suite.PINS, name, dict(updated, version=pin["version"]))
    files = suite.assemble(tmp_path)
    pins = json.loads(files["applications.json"])
    handover = tmp_path / "Apps/Handover" / pins["Handover"]["entry"]
    assert (handover.parent / "../../EDWall.html").resolve() == tmp_path / "EDWall.html"
    assert b"edwall.handover.catalog.v1" in files["EDWall.html"]
    for sender, receiver, relative in [
        ("Standard", "3D", "../3D/EDWall-3D.html"),
        ("3D", "Audit", "../Audit/EDWall-Audit-Portable-0.1.0rc8/Audit-Portable.html"),
        ("Audit", "Handover", "../../Handover/Handover.html"),
    ]:
        sender_path = tmp_path / "Apps" / sender / pins[sender]["entry"]
        receiver_path = tmp_path / "Apps" / receiver / pins[receiver]["entry"]
        assert (sender_path.parent / relative).resolve() == receiver_path
        assert receiver_path.relative_to(tmp_path).as_posix() in files


def test_coordinated_release_uses_actual_audit_version_without_moving_its_entry():
    pages = {name: b"<html>" for name in suite.MODULES}
    pages["Audit"] = b'<meta name="application-version" content="0.1.0rc10">'
    entry = suite.integrated_entries(pages)["Audit"]
    assert entry["version"] == "0.1.0rc10"
    assert entry["entry"] == "Apps/Audit/" + suite.PINS["Audit"]["entry"]
    assert entry["sha256"] == sha256(pages["Audit"]).hexdigest()
    assert suite.application_entry("Audit", pages["Audit"])["version"] == suite.PINS["Audit"]["version"]
    for invalid in (b"no declaration", pages["Audit"] * 2, pages["Audit"].replace(b"rc10", b"<x>")):
        with pytest.raises(ValueError, match="Audit application version"):
            suite.integrated_entries({**pages, "Audit": invalid})
    with pytest.raises(ValueError, match="four"):
        suite.integrated_entries({})
