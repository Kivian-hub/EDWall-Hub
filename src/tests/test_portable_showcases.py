"""Portable Hub showcases (DEF-004): offline, kind=view, agreed group, revoke, re-issue."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_build():
    spec = importlib.util.spec_from_file_location("portable_build", ROOT / "src" / "portable" / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _script():
    return (ROOT / "src" / "portable" / "local_records.js").read_text(encoding="utf-8")


def test_portable_contains_showcases():
    build = _load_build()
    page = build.render_hub({"modules": [], "name": "Demo"}, ())
    assert "Local showcases (offline)" in page
    assert "edwall.showcases.v1." in page
    assert "#showcase=" in page
    script = _script()
    assert "NPS" not in script and "KOT" not in script


def test_server_build_has_no_showcases():
    build = _load_build()
    page = build.render_hub({"modules": [], "name": "Demo"}, (), server="http://127.0.0.1")
    assert "edwall.showcases.v1." not in page


def test_showcase_model_guards():
    script = _script()
    assert "sessionStorage" in script and "localStorage" in script
    assert 'kind: "view"' in script
    assert "Only kind 'view' can be saved" in script
    assert "Only R05 can create" in script
    assert "Only the owner R05 can publish" in script
    assert "not in the agreed group" in script
    assert 'v.status === "revoked"' in script
    assert "Old link refused" in script
    assert "newId" in script and "getRandomValues" in script
    assert "fetch(" not in script and "XMLHttpRequest" not in script
    for role in ("R05", "R08", "R10", "R17"):
        assert role in script
