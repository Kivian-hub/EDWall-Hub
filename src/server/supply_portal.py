"""Same-origin training screens for an explicitly enabled embedded Contracts project."""
import hashlib
from importlib import import_module
import json
import re
import shutil
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from zipfile import BadZipFile


def check_dependencies():
    for module in ("pypdf", "reportlab"):
        try:
            import_module(module)
        except ImportError as exc:
            raise ValueError(f"Supply office requires {module}. Install the Contracts supply extra.") from exc


def start(root, path):
    path = path.resolve()
    if not path.is_relative_to(root.resolve()) or path.name != "project.json":
        raise ValueError("Use a project.json file under Hub/.local")
    config = json.loads(path.read_bytes())
    project = config.get("project")
    if project not in {"NPS", "KOT"}:
        raise ValueError("Unknown training project")
    original = (path.parent / "original").resolve()
    work = (path.parent / "supply").resolve()
    if original.parent != path.parent or work.parent != path.parent:
        raise ValueError("Project directories must be local")
    index = (original / "SHA256SUMS.txt").read_bytes()
    if hashlib.sha256(index).hexdigest() != config.get("source"):
        raise ValueError("Unexpected supply source")
    pins = {}
    for line in index.decode("utf-8-sig").splitlines():
        sha, sep, name = line.partition("  ")
        file = (original / name).resolve()
        if (not sep or not re.fullmatch("[a-f0-9]{64}", sha) or not file.is_relative_to(original)
                or file.relative_to(original).as_posix() != name or name in pins):
            raise ValueError("Invalid supply inventory")
        pins[name] = sha
    check_dependencies()
    try:
        from edwall_contracts.supply_office import Office
    except ImportError as exc:
        raise ValueError("Supply office needs the local Contracts library") from exc
    return Office(work, project, original, {project + "/" + n: h for n, h in pins.items()},
                  config["requests"], shutil.which("node"))


def page(office):
    base = Path(__file__).parent
    template = (base / "supply_portal.html").read_text("utf-8")
    return (template.replace("@@PROJECT@@", office.project)
            .replace("@@ONBOARD@@", "yes" if office.setup else "no")
            .replace("@@APP@@", (base / "supply_portal.js").read_text("utf-8")))


def action(handler, office):
    try:
        cookie = SimpleCookie(handler.headers.get("Cookie", ""))
        token = cookie["edwall_contracts"].value if "edwall_contracts" in cookie else ""
        body = handler.json_body(maximum=24 * 1024 * 1024)
        cmd = body["action"]
        header = None
        attrs = "; Path=/supply-office; HttpOnly; SameSite=Strict"
        if cmd == "enroll":
            result = {"accounts": office.enroll(body["code"], body["file"])}
        elif cmd == "login":
            token = office.login(body["name"], body["password"])
            result = office.identity(token)
            header = "edwall_contracts=" + token + attrs
        elif cmd == "identity":
            result = office.identity(token)
        elif cmd == "logout":
            office.logout(token)
            result = {}
            header = "edwall_contracts=; Max-Age=0" + attrs
        else:
            result = office.request(token, body)
        handler.reply(200, result, cookie=header)
    except (KeyError, TypeError, ValueError, CookieError, BadZipFile) as exc:
        code = getattr(exc, "code", "INVALID_REQUEST")
        handler.error(403 if code in {"ACCESS_DENIED", "PROJECT_MISMATCH", "MODULE_DISABLED"} else 400, code)
    except (OSError, RuntimeError):
        handler.error(409, "FILE_UNAVAILABLE")
