"""The opt-in local host must keep Hub and Contracts sessions separate."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


def test_office_is_a_separate_scope():
    from server import supply_portal
    office = Mock(setup=None, project="KOT")
    office.login.return_value = "supply-session"
    office.identity.return_value = {"actor": "KOT-R09", "project": "KOT"}
    handler = Mock(headers={"Cookie": "edwall_session=ordinary"})
    handler.json_body.return_value = {"action": "login", "name": "KOT-R09", "password": "example"}
    supply_portal.action(handler, office)
    assert handler.reply.call_args.kwargs["cookie"] == (
        "edwall_contracts=supply-session; Path=/supply-office; HttpOnly; SameSite=Strict")
    assert "supply-session" not in str(handler.reply.call_args.args)
    handler.json_body.return_value = {"action": "queue", "project": "KOT"}
    supply_portal.action(handler, office)
    office.request.assert_called_once_with("", handler.json_body.return_value)
    handler.headers = {"Cookie": "edwall_session=ordinary; edwall_contracts=scoped"}
    supply_portal.action(handler, office)
    office.request.assert_called_with("scoped", handler.json_body.return_value)
    handler.json_body.return_value = {"action": "logout"}
    supply_portal.action(handler, office)
    office.logout.assert_called_once_with("scoped")


def test_registration_key_not_in_html():
    from server import supply_portal
    content = supply_portal.page(SimpleNamespace(setup="confidential", project="KOT"))
    assert "confidential" not in content
    assert "KOT" in content


def test_rejects_untrusted_project_path(tmp_path):
    from server import supply_portal
    path = tmp_path/"project.json"
    path.write_text(json.dumps({"project": "../", "requests": "0"*64}))
    with pytest.raises(ValueError):
        supply_portal.start(tmp_path, path)


@pytest.mark.parametrize("missing", ["pypdf", "reportlab"])
def test_missing_supply_dependency_is_reported_before_registration(monkeypatch, missing):
    from server import supply_portal
    import sys
    monkeypatch.setitem(sys.modules, missing, None)
    if missing == "reportlab":
        monkeypatch.setitem(sys.modules, "pypdf", Mock())
    with pytest.raises(ValueError, match=missing):
        supply_portal.check_dependencies()


def test_supply_profiles_include_both_e04_versions():
    from server._wire import profiles
    from pathlib import Path
    catalog = Path(profiles.__file__).parent
    for name in ("e04-0.2.0.json", "e04-0.3.0.json"):
        assert json.loads((catalog / name).read_bytes())
    assert (catalog / "supply_books.mjs").is_file()
