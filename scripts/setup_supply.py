"""Interactive local first-use installer for a new training organization. Never opens an existing database."""
import argparse
import html
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))

from server import assignments
from server.store import Store
from read_supply import load_source


def provision(path, catalog, people, previews=None, *, desk=None):
    if path.exists():
        raise FileExistsError(path)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        target = Path(temp)/"new.sqlite3"
        store = Store(target)
        credentials = {}
        for account, role in people.items():
            password = secrets.token_urlsafe(21)
            store.add_user(account, role, password)
            credentials[account] = password
        if desk:
            from server import dispatch
            dispatch.prepare(store, catalog["project"], desk)
        assignments.stage(store, catalog, previews=previews)
        os.link(target, path)
    return credentials


class Setup(BaseHTTPRequestHandler):
    """Single-use operator window. No file names, users or rights come from the network."""
    def log_message(self, *args):
        return

    def valid(self):
        return (self.path == "/" and time.monotonic() < self.server.expires
                and self.headers.get_all("Host") == [self.server.host]
                and not self.server.finished)

    def send(self, body, code=200):
        raw = body.encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy","same-origin")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.valid():
            return self.send("", 404)
        self.send(page(self.server.project, self.server.people, epc=self.server.pins))

    def do_POST(self):
        from urllib.parse import parse_qs
        service = self.server
        if service.pins:
            try:
                logins = self.epc()
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                return self.send(page(service.project, {}, True, service.pins), 403)
            return self.complete(logins)
        size = self.headers.get("Content-Length", "")
        if not (self.valid() and self.headers.get_all("Origin") == ["http://"+service.host]
                and re.fullmatch("[0-9]{1,3}",size) and self.headers.get_content_type() ==
                "application/x-www-form-urlencoded"):
            return self.send("", 403)
        values = parse_qs(self.rfile.read(int(size)).decode("ascii",errors="replace"))
        key = values.get("code",[""])[0]
        if not key.isascii() or not secrets.compare_digest(key,service.code) or values.get("confirm") != ["yes"]:
            return self.send(page(service.project,service.people,True),403)
        logins = provision(service.path, service.catalog, service.people)
        self.complete(logins)

    def epc(self):
        from epc_source import multipart, workspace
        from server.assignment_inventory import require
        service = self.server
        length = self.headers.get("Content-Length", "")
        require(self.valid() and self.headers.get_all("Origin") == ["http://"+service.host]
                and self.headers.get_all("Content-Length") == [length]
                and re.fullmatch("[0-9]{1,7}",length) and not self.headers.get("Transfer-Encoding"))
        fields = multipart(self.headers.get("Content-Type", ""), self.rfile.read(int(length)))
        require(fields["confirm"] == b"yes" and secrets.compare_digest(fields["code"],service.code.encode()))
        with tempfile.TemporaryDirectory(dir=service.path.parent) as temp:
            target = Path(temp)/"epc"
            catalog, people = workspace(service.source, target, fields, service.pins)
            return provision(service.path, catalog, people, target/"previews")

    def complete(self, logins):
        service = self.server
        service.finished = True
        rows = "".join(f"<tr><th>{html.escape(person)}</th><td>{password}</td></tr>"
                       for person,password in sorted(logins.items()))
        self.send(STYLE + """<main><h1>Accounts created · Учётные записи созданы</h1>
        <p>Private training logins. Hand each person only their own password, then close this window.
        R05 must open the project and approve requests. R17 applies them separately.</p>
        <p>Учебные пароли показаны один раз. Передайте каждому только его пароль и закройте окно.
        Открытие проекта и согласование заявок выполняет R05, применение выполняет R17.</p>
        <table>""" + rows + "</table></main>")


STYLE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>EDWall Hub · Training</title>
<style>body{font:17px/1.5 'Segoe UI',sans-serif;color:#173946;background:#f3f6f8}
main{max-width:800px;margin:4vh auto;padding:2rem;background:white;border-top:4px solid #007168}
h1{font-size:1.55rem}input,button{font:inherit;padding:.5rem}button{background:#095d5c;color:white}
th,td{border-bottom:1px solid #9fafb6;text-align:left;padding:.4rem}td{font-family:monospace}
@media(prefers-color-scheme:dark){body{background:#101b20;color:#e0eeef}main{background:#192b33}}</style>"""


def page(project, people, retry=False, epc=None):
    title = html.escape(project)
    roster = html.escape(" · ".join(sorted(people)))
    if epc:
        files = "".join(f'<p><label>{title} <input required type="file" name="{key}"></label></p>'
                        for key,title in [("risk","3D risk PDF · Отчёт 3D"),("V1","V1 JSON"),("V2","V2 JSON")])
        return STYLE + f"""<main><h1>EDWall Hub · {title} · EPC</h1>
        <p>Training only. Check the 3D exports against the project before creating requests.</p>
        <p>Учебный проект. Выберите отчёт и две проверки модели. Права требуют отдельного согласования.</p>
        {'<p role="alert">Check the files and setup code · Проверьте файлы и код установки</p>' if retry else ''}
        <form method="post" enctype="multipart/form-data" autocomplete="off">{files}
        <label>Setup code · Код установки <input type="password" name="code" required></label>
        <p><label><input type="checkbox" name="confirm" required value="yes">
        New workspace · Новый стенд {title}</label></p>
        <button>Prepare requests · Подготовить заявки</button></form></main>"""
    return STYLE + f"""<main><h1>EDWall Hub · {title}</h1><p>Training only. Verified source files
    for the project structure, tags and supply register. No approvals will be issued.</p>
    <p>Проверены исходные файлы структуры объекта, тегов и поставок.
    Будут подготовлены учётные записи и заявки без выдачи прав.</p><p>{roster}</p>
    {'<p role="alert">Check code and confirmation · Проверьте код и подтверждение</p>' if retry else ''}
    <form method="post" autocomplete="off">
    <label>Local setup code · Код с экрана установки <input type="password" name="code" required></label>
    <p><label><input type="checkbox" name="confirm" required value="yes">
    New training workspace · Новый учебный стенд {title}</label></p>
    <button>Prepare requests · Подготовить заявки</button></form></main>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("database", type=Path)
    parser.add_argument("--epc-sha256",nargs=3,metavar=("PDF","V1","V2"),
                        help="Require EPC intake with reviewed 3D comparison and two scan digests")
    args = parser.parse_args()
    path, source = args.database.resolve(), args.folder.resolve()
    if (not path.is_relative_to((ROOT/".local").resolve()) or path.suffix != ".sqlite3"
            or path.exists() or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,23}",source.name)):
        parser.error("Use a new Hub/.local database and a training source directory named for the project")
    if args.epc_sha256 and not all(re.fullmatch("[a-f0-9]{64}",s) for s in args.epc_sha256):
        parser.error("Expected three SHA-256 digests")
    catalog, people = (None,{}) if args.epc_sha256 else load_source(source,source.name)
    path.parent.mkdir(parents=True,exist_ok=True)
    with HTTPServer(("127.0.0.1",0),Setup) as service:
        service.pins, service.source = args.epc_sha256, source
        service.timeout = 1
        service.host = f"127.0.0.1:{service.server_port}"
        service.expires = time.monotonic()+600
        service.project, service.people = source.name, people
        service.finished,service.path,service.catalog = False,path,catalog
        service.code = secrets.token_urlsafe(24)
        print(f"Setup http://{service.host}/",flush=True)
        print(f"Code {service.code}",flush=True)
        while not service.finished and time.monotonic()<service.expires:
            service.handle_request()
        if not service.finished:
            parser.error("The local setup window expired")


if __name__ == "__main__":
    main()
