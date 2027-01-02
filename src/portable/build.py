"""Build the offline Hub and its independent demonstration entry points."""

import argparse
import json
from html import escape
from pathlib import Path


SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parents[1]
OUTPUT = ROOT / "portable"
MODULES = ("Standard", "Audit", "3D", "Handover")

# Pinned copy of the Contracts route matrix for standalone builds. Project
# uploads and the sender's presence in the catalog cannot change support.
ROUTE_MATRIX = {
    "version": "0.1.0",
    "routes": [
        {"sender": "Standard", "receiver": "3D", "profile": "standard",
         "version": "1.1.0", "formats": ["csv", "xlsx"], "supported": True},
        {"sender": "Standard", "receiver": "3D", "profile": "synapse",
         "version": "2.0.0", "formats": ["csv", "xlsx"], "supported": False},
    ],
}


def inline_script(value):
    return value.replace("</", "<\\/")


def sample_project(modules):
    data = json.loads((ROOT / "fixtures/hub-project.json").read_text(encoding="utf-8"))
    for module in data["modules"]:
        module["demoEntry"] = module["id"] in modules
        if module["demoEntry"] and module["version"] is None:
            module["version"] = "0.1.0-demo"
    return data


def style():
    return "".join(SOURCE.joinpath(name).read_text(encoding="utf-8") for name in ("base.css", "hub.css", "register-view.css"))


def publications():
    return inline_script(ROOT.joinpath("fixtures/hub-publications.json").read_text(encoding="utf-8"))


DOCUMENT_SCRIPTS = ("document-register.js", "pdf-reader.js", "ocr-loader.js", "pdf-review.js")
STATIC_SCRIPTS = (*DOCUMENT_SCRIPTS, "offline-ocr.js")


def workspace_style():
    return style() + ROOT.joinpath("src/server/registered-receipts.css").read_text(encoding="utf-8")


def render_hub(project, modules, server=None, *, applications=None):
    if applications and server is not None:
        raise ValueError("File entry points are only available in the Portable suite")
    profile = {"modules": modules, "server": server}
    if applications:
        profile["applications"] = applications
    assets = {
        "STYLE": style() if server is None else "",
        "APPEARANCE": appearance(),
        "FIXTURE": inline_script(json.dumps(project, ensure_ascii=False)),
        "STRINGS": inline_script(SOURCE.joinpath("strings.js").read_text(encoding="utf-8")),
        "DOCUMENTS": "" if server is not None else "\n".join(inline_script(SOURCE.joinpath(name).read_text(encoding="utf-8"))
                               for name in ("document-register.js", "pdf-reader.js", "offline-ocr.js", "pdf-review.js")),
        "PROJECT": inline_script(SOURCE.joinpath("project.js").read_text(encoding="utf-8")),
        "RECEIVE": inline_script(SOURCE.joinpath("receive.js").read_text(encoding="utf-8")) if server is None else "",
        "LOCAL_JOURNAL": SOURCE.joinpath("local_journal.html").read_text(encoding="utf-8") if server is None else "",
        "LOCAL_RECORDS": "" if server is not None else "\n".join(
            inline_script(SOURCE.joinpath(name).read_text(encoding="utf-8"))
            for name in ("local_records.js", "local_journal.js")
        ),
        "APP": "\n".join(inline_script(SOURCE.joinpath(name).read_text(encoding="utf-8"))
                         for name in ("register-index.js", "register-view.js", "hub.js")),
        "PROFILE": inline_script(json.dumps(profile, ensure_ascii=False)),
        "ROUTES": inline_script(json.dumps(ROUTE_MATRIX)),
        "EDITION": "Server" if server is not None else "Portable",
        "CONNECT": "'none'" if server is None else "'self'",
        "PUBLICATIONS": publications(),
        "EXCHANGE": inline_script(SOURCE.joinpath("exchange.js").read_text(encoding="utf-8")),
        "HUB_EXCHANGE": inline_script(SOURCE.joinpath("hub-exchange.js").read_text(encoding="utf-8")),
        "SERVER_APP": "" if server is None else "\n".join(
            inline_script(ROOT.joinpath("src/server", name).read_text(encoding="utf-8"))
            for name in ("transfer-map.js", "baselines.js", "navigation.js", "registered-receipts.js",
                         "registered-deliveries.js",
                         "task-list.js", "support.js", "workspace.js", "model_route.js", "exchange_status.js")
        ),
    }
    page = SOURCE.joinpath("hub.html").read_text(encoding="utf-8")
    if server is not None:
        tags = "".join(f'<script src="/assets/{name}"></script>' for name in DOCUMENT_SCRIPTS)
        page = page.replace('<style>@@STYLE@@</style>', '<link rel="stylesheet" href="/assets/workspace.css">')
        page = page.replace("style-src 'unsafe-inline'; script-src 'unsafe-inline'",
                            "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
        page = page.replace('<script>\n"use strict";', tags + '<script>\n"use strict";')
    for name, content in assets.items():
        page = page.replace(f"@@{name}@@", content)
    return page


def appearance():
    return inline_script(SOURCE.joinpath("appearance.js").read_text(encoding="utf-8"))


def render_module(name, edition="Portable"):
    module_page = SOURCE.joinpath("module.html").read_text(encoding="utf-8")
    exchange = ""
    if edition == "Portable":
        data = inline_script(json.dumps(sample_project(MODULES), ensure_ascii=False))
        fixture = f"const moduleFixture = {data};\nconst modulePublications = {publications()};\n"
        exchange = fixture + inline_script(SOURCE.joinpath("exchange.js").read_text(encoding="utf-8"))
        exchange += "\n" + inline_script(SOURCE.joinpath("module-exchange.js").read_text(encoding="utf-8"))
    return (module_page.replace("@@APPEARANCE@@", appearance()).replace("@@STYLE@@", style()).replace("@@MODULE@@", escape(name))
            .replace("@@HUB_URL@@", "EDWall.html" if edition == "Portable" else "./")
            .replace("@@EDITION@@", edition).replace("@@MODULE_EXCHANGE@@", exchange))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modules", nargs="*", choices=MODULES)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    modules = (MODULES[:2] if args.modules is None
               else tuple(name for name in MODULES if name in args.modules))
    output = args.output.resolve()
    if output == ROOT or not output.is_relative_to(ROOT) or output.is_relative_to(ROOT / "legacy"):
        parser.error("Choose a Hub build directory outside legacy")
    output.mkdir(exist_ok=True, parents=True)
    (output / "EDWall.html").write_text(render_hub(sample_project(modules), modules), encoding="utf-8", newline="\n")
    for name in modules:
        (output / f"{name}.html").write_text(render_module(name), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
