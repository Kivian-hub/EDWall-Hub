"""One-use local installation window for the desktop training analytics project."""

import argparse
import re
import secrets
import tempfile
import time
from http.server import HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from reporting import workspace
from setup_supply import ROOT, Setup, provision
from local_window import words


class ReportSetup(Setup):
    def do_GET(self):
        if not self.valid():
            return self.send("", 404)
        self.window()

    def window(self, error=False):
        warning = words("Check the sources and code.", "Проверьте источники и код.")
        problem = f'<p role="alert">{warning}</p>' if error else ""
        if self.server.dispatch:
            title = words("EPC exchange journal","Журнал обменов EPC")
            intro = words("Check the project manifest SHA256SUMS.txt","Сверьте опись проекта SHA256SUMS.txt")
        else:
            title = words("Analytics","Аналитика")
            intro = words("Manifest SHA-256","SHA-256 описи")
        self.send(
            f"""<main><h1>EDWall Hub · {self.server.project} · {title}</h1>
        <p>{words("Training project. Check the manifest and deliveries. Access requires separate approval.",
                  "Учебный проект. Сверьте опись исходных данных и состав выдачи. Выдача прав требует отдельного согласования.")}</p>
        {problem}<form method="post" autocomplete="off">
        <label>{intro} <input name="pin" required size="36"></label>
        <p><label>{words("Setup code","Код установки")} <input type="password" name="code" required></label></p>
        <label><input type="checkbox" required name="confirm" value="yes">{words("New project","Новый проект")}</label>
        <p><button>{words("Prepare requests","Подготовить заявки")}</button></p></form></main>""",
            403 if error else 200,
        )

    def do_POST(self):
        server = self.server
        size = self.headers.get("Content-Length", "")
        if not (
            self.valid()
            and self.headers.get_all("Origin") == ["http://" + server.host]
            and self.headers.get_all("Content-Length") == [size]
            and not self.headers.get("Transfer-Encoding")
            and re.fullmatch("[0-9]{1,3}", size)
            and self.headers.get_content_type() == "application/x-www-form-urlencoded"
        ):
            return self.send("", 403)
        fields = parse_qs(self.rfile.read(int(size)).decode("ascii", errors="replace"))
        pin = fields.get("pin", [""])[0]
        code = fields.get("code", [""])[0]
        if not (
            fields.get("confirm") == ["yes"]
            and code.isascii()
            and secrets.compare_digest(code, server.code)
            and re.fullmatch("[a-f0-9]{64}", pin)
        ):
            return self.window(True)
        try:
            with tempfile.TemporaryDirectory(dir=server.path.parent) as tmp:
                previews = Path(tmp) / "previews"
                if server.dispatch:
                    import dispatch_index

                    catalog, people, desk = dispatch_index.workspace(server.source, pin)
                    logins = provision(server.path, catalog, people, desk=desk)
                else:
                    catalog, people = workspace(
                        server.source, server.review, pin, previews
                    )
                    logins = provision(server.path, catalog, people, previews)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError, OSError):
            return self.window(True)
        self.complete(logins)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument(
        "review", nargs="?", type=Path, help="Review data for analytics only"
    )
    parser.add_argument("database", type=Path)
    parser.add_argument(
        "--dispatch",
        action="store_true",
        help="Prepare an isolated EPC exchange journal",
    )
    args = parser.parse_args()
    if not args.dispatch and not args.review:
        parser.error("Analytics requires the reviewed sources")
    path = args.database.resolve()
    if (
        not path.is_relative_to((ROOT / ".local").resolve())
        or path.suffix != ".sqlite3"
        or path.exists()
        or args.source.resolve().name not in {"NPS", "KOT"}
    ):
        parser.error("Specify a training project and a new Hub/.local database")
    path.parent.mkdir(parents=True, exist_ok=True)
    with HTTPServer(("127.0.0.1", 0), ReportSetup) as service:
        service.dispatch = args.dispatch
        service.source, service.review = (
            args.source.resolve(),
            args.review.resolve() if args.review else None,
        )
        service.timeout = 1
        service.host = f"127.0.0.1:{service.server_port}"
        service.expires = time.monotonic() + 600
        service.project = service.source.name
        service.finished, service.path = False, path
        service.code = secrets.token_urlsafe(24)
        print(f"Setup http://{service.host}/", flush=True)
        print(f"Code {service.code}", flush=True)
        while not service.finished and time.monotonic() < service.expires:
            service.handle_request()
        if not service.finished:
            parser.error("The local setup window expired")


if __name__ == "__main__":
    main()
