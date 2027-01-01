"""Portable Hub local views are now showcases (DEF-004). Server must not have them."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_build():
    spec = importlib.util.spec_from_file_location("portable_build", ROOT / "src" / "portable" / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_portable_contains_local_showcases():
    build = _load_build()
    page = build.render_hub({"modules": [], "name": "Demo"}, ())
    assert "local-views" in page
    assert "edwall.showcases.v1." in page
    script = (ROOT / "src" / "portable" / "local_records.js").read_text(encoding="utf-8")
    assert "NPS" not in script and "KOT" not in script


def test_server_build_has_no_local_showcases():
    build = _load_build()
    page = build.render_hub({"modules": [], "name": "Demo"}, (), server="http://127.0.0.1")
    assert "edwall.showcases.v1." not in page


def test_unique_control_ids_for_publish():
    script = (ROOT / "src" / "portable" / "local_records.js").read_text(encoding="utf-8")
    assert '"lv-publish-list"' in script
    assert '"lv-publish"' in script
    assert 'datalist id="lv-publish"' not in script


def test_rbac_no_hardcoded_owner_and_bilingual_ui():
    script = (ROOT / "src" / "portable" / "local_records.js").read_text(encoding="utf-8")
    assert 'owner: "R05"' not in script
    assert 'core.revoke(x, "R05")' not in script
    assert "EPC-042" not in script
    assert "innerHTML" not in script
    assert "core.canList(" in script
    assert "Локальные витрины (офлайн)" in script


def test_deep_link_survives_new_session():
    script = (ROOT / "src" / "portable" / "local_records.js").read_text(encoding="utf-8")
    assert "edwall.showcases.last" in script
    assert "hashchange" in script
    assert "openFromHash" in script


def test_local_views_script_is_offline():
    text = (ROOT / "src" / "portable" / "local_records.js").read_text(encoding="utf-8")
    assert "fetch(" not in text and "XMLHttpRequest" not in text
    assert "localStorage" in text and "sessionStorage" in text
    assert "R05" in text and "R08" in text and "R10" in text and "R17" in text
