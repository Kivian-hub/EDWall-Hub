"""Run the synthetic Hub Server workspace on the local machine."""

import argparse
import getpass
import json
import os
import secrets
import sqlite3
import time
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from portable.build import MODULES, ROOT, render_hub, render_module, style, appearance
from server.ew02 import Ew02Error, Ew02Routes
from server.ew04 import Ew04Routes
from server.intake import IntakeStore
from server.registered_dispatch import DispatchError, MAX_DISPATCH, RegisteredDispatch, unique_members
from server.registered_receipts import RegisteredReceipts
from server.store import Conflict, Forbidden, Store


SOURCE = Path(__file__).resolve().parent
SESSION_AGE = 8 * 60 * 60
MAX_SESSIONS = 1024


class HubServer(ThreadingHTTPServer):
    def __init__(self, store, port, *, transfer_kit=None, baseline_workspace=None, ew02_ledger=None,
                 ew02_live_url=None, ew02_bearer_token=None, ew04_status_ledger=None,
                 handover_registration=None, handover_session=None, handover_read_session=None):
        if transfer_kit is not None:
            from server.transfer import LocalTransfer
            self.transfer = LocalTransfer(store, transfer_kit)
        else:
            self.transfer = None
        self.baselines = None
        self.navigation = None
        if baseline_workspace is not None:
            from server.baselines import BaselineStore, CatalogError
            try:
                self.baselines = BaselineStore(baseline_workspace)
                navigation_index = self.baselines.file("navigation.json")
                if navigation_index.is_file():
                    from server.navigation import Navigation
                    self.navigation = Navigation(self.baselines, navigation_index)
            except CatalogError as error:
                raise ValueError(str(error)) from error
        self.ew02 = None
        if ew02_ledger is not None:
            try:
                self.ew02 = Ew02Routes(ew02_ledger, live_url_template=ew02_live_url,
                                       bearer_token=ew02_bearer_token)
            except (OSError, ValueError) as error:
                raise ValueError(str(error)) from error
        self.ew04 = None
        if ew04_status_ledger is not None:
            try:
                self.ew04 = Ew04Routes(ew04_status_ledger)
            except (OSError, ValueError) as error:
                raise ValueError(str(error)) from error
        self.store = store
        self.intake = IntakeStore(store.database)
        self.handover_dispatch = (RegisteredDispatch(self.intake, RegisteredReceipts(store),
                                                     handover_registration, handover_session, handover_read_session)
                                  if handover_registration is not None else None)
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.sessions = {}
        self.session_lock = Lock()

    def start_session(self, user, previous):
        with self.session_lock:
            now = time.monotonic()
            self.sessions = {key: value for key, value in self.sessions.items() if value[1] > now}
            self.sessions.pop(previous, None)
            while len(self.sessions) >= MAX_SESSIONS:
                oldest = min(self.sessions, key=lambda key: self.sessions[key][1])
                self.sessions.pop(oldest, None)
            token = secrets.token_urlsafe(32)
            self.sessions[token] = (user, now + SESSION_AGE)
            return token

    def end_session(self, token):
        with self.session_lock:
            self.sessions.pop(token, None)

    def current_user(self, token):
        with self.session_lock:
            user, expiry = self.sessions.get(token, (None, 0))
            if expiry <= time.monotonic():
                self.sessions.pop(token, None)
                return None, None
        return user, self.store.role(user)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self, _format, *_args):
        # URLs may carry context identifiers. Keep them out of access logs.
        return

    def reply(self, status, data, content_type="application/json; charset=utf-8", cookie=None):
        body = data.encode("utf-8") if isinstance(data, str) else json.dumps(data).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            csp = (
                "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                "base-uri 'none'; form-action 'none'; connect-src 'self'; frame-ancestors 'none'"
                if content_type.startswith("text/html")
                else "frame-ancestors 'none'"
            )
            self.send_header("Content-Security-Policy", csp)
            self.send_header("Referrer-Policy", "no-referrer")
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            return

    def error(self, status, code):
        self.reply(status, {"error": code})

    def html(self, page):
        self.reply(HTTPStatus.OK, page, "text/html; charset=utf-8")

    def token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        item = cookie.get("hub_session")
        return item.value if item else None

    def permitted_host(self):
        if self.headers.get_all("Host") == [self.server.origin.removeprefix("http://")]:
            return True
        self.error(HTTPStatus.BAD_REQUEST, "invalid_host")
        return False

    def do_GET(self):
        if not self.permitted_host():
            return
        path = urlsplit(self.path).path
        user, role = self.server.current_user(self.token())
        if not role:
            if path == "/":
                page = SOURCE.joinpath("login.html").read_text(encoding="utf-8")
                self.html(page.replace("@@STYLE@@", style()).replace("@@APPEARANCE@@", appearance()))
            else:
                self.error(HTTPStatus.UNAUTHORIZED, "sign_in_required")
            return
        if path == "/api/transfer":
            self.transfer_command(user, role)
            return
        if path == "/api/handover/receipts":
            self.handover_receipts(role, urlsplit(self.path).query)
            return
        if path == "/api/handover/deliveries":
            self.handover_deliveries(role)
            return
        if path == "/api/baselines":
            self.baseline_command(user, role, query=urlsplit(self.path).query)
            return
        if path in ("/api/navigation", "/api/navigation/source"):
            self.navigation_query(role, path.endswith("/source"), urlsplit(self.path).query)
            return
        if path == "/api/ew02":
            self.ew02_command(role)
            return
        if path == "/api/ew04":
            if self.server.ew04 is None:
                self.error(HTTPStatus.NOT_FOUND, "not_found")
            else:
                self.reply(HTTPStatus.OK, self.server.ew04.catalog())
            return
        if path == "/api/intake":
            self.reply(HTTPStatus.OK, self.server.intake.snapshot())
            return
        if path in ("/", "/api/workspace"):
            view = self.server.store.workspace()
            view.update(user=user, role=role, transferEnabled=role == "coordinator" and self.server.transfer is not None,
                        handoverReceiptsEnabled=role == "coordinator" and self.server.handover_dispatch is not None,
                        handoverActivationEnabled=role == "coordinator" and self.server.handover_dispatch is not None
                        and self.server.handover_dispatch.read_session is not None,
                        baselineEnabled=self.server.baselines is not None, navigationEnabled=self.server.navigation is not None,
                        ew02Enabled=self.server.ew02 is not None, ew04Enabled=self.server.ew04 is not None)
            if path == "/api/workspace":
                self.reply(HTTPStatus.OK, view)
            else:
                identity = {key: view[key] for key in ("user", "role", "revision", "transferEnabled", "handoverReceiptsEnabled",
                                                      "handoverActivationEnabled",
                                                      "baselineEnabled", "navigationEnabled", "ew02Enabled",
                                                      "ew04Enabled")}
                self.html(render_hub(view["project"], view["modules"], identity))
            return
        module = path.removeprefix("/").removesuffix(".html")
        if path == f"/{module}.html" and module in MODULES and module in self.server.store.workspace()["modules"]:
            self.html(render_module(module, "Server"))
            return
        self.error(HTTPStatus.NOT_FOUND, "not_found")

    def json_body(self, maximum=16384, *, object_pairs_hook=unique_members):
        length = self.headers.get("Content-Length", "")
        if self.headers.get_content_type() != "application/json" or not length.isascii() or not length.isdecimal():
            raise ValueError("invalid_request")
        if len(length) > len(str(maximum)) or not 0 < int(length) <= maximum:
            raise ValueError("invalid_request")
        raw = self.rfile.read(int(length))
        if len(raw) != int(length):
            raise ValueError("invalid_request")
        body = json.loads(raw, object_pairs_hook=object_pairs_hook)
        if not isinstance(body, dict):
            raise ValueError("invalid_request")
        return body

    def do_POST(self):
        if not self.permitted_host():
            return
        if self.headers.get_all("Origin") != [self.server.origin]:
            self.error(HTTPStatus.FORBIDDEN, "invalid_origin")
            return
        path = urlsplit(self.path).path
        try:
            token = self.token()
            if path == "/api/handover/dispatch":
                self.dispatch_handover(token)
                return
            if path == "/api/handover/activation-status":
                self.observe_handover_activation(token)
                return
            if path == "/api/handover/observe-delivery":
                self.observe_handover_delivery(token)
                return
            body = self.json_body()
            if path == "/api/login":
                self.login(body, token)
                return
            user, role = self.server.current_user(token)
            if not role:
                self.error(HTTPStatus.UNAUTHORIZED, "sign_in_required")
            elif path == "/api/logout":
                self.server.end_session(token)
                self.reply(HTTPStatus.OK, {}, cookie="hub_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")
            elif path == "/api/registry":
                self.reply(HTTPStatus.OK, self.server.store.register(user, body))
            elif path == "/api/transfer":
                self.transfer_command(user, role, body)
            elif path == "/api/ew02":
                self.ew02_command(role, body)
            elif path == "/api/baselines":
                if body:
                    raise ValueError("invalid_request")
                self.baseline_command(user, role, rebuild=True)
            elif path in ("/api/intake/E25", "/api/intake/E26", "/api/intake/E27", "/api/intake/E28"):
                if role != "coordinator":
                    raise Forbidden
                self.intake_submit(path.rsplit("/", 1)[1], body)
            elif path == "/api/intake/E29":
                if role != "coordinator":
                    raise Forbidden
                self.intake_assemble(body)
            else:
                self.error(HTTPStatus.NOT_FOUND, "not_found")
        except (ValueError, RecursionError, TimeoutError):
            self.error(HTTPStatus.BAD_REQUEST, "invalid_request")
        except Forbidden:
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
        except Conflict as error:
            self.error(HTTPStatus.CONFLICT, str(error))
        except sqlite3.OperationalError:
            self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")

    def dispatch_handover(self, token):
        dispatcher = self.server.handover_dispatch
        if dispatcher is None:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
            return
        _, role = self.server.current_user(token)
        if not role:
            self.error(HTTPStatus.UNAUTHORIZED, "sign_in_required")
        elif role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
        else:
            try:
                result = dispatcher.dispatch(self.json_body(MAX_DISPATCH, object_pairs_hook=unique_members))
            except DispatchError as error:
                self.error(error.status, str(error))
            else:
                self.reply(HTTPStatus.OK, result)

    def handover_receipts(self, role, query):
        dispatcher = self.server.handover_dispatch
        if dispatcher is None:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
            return
        if role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
            return
        before = None
        if query:
            try:
                params = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=1)
                raw, = params["before"]
                if not raw.isascii() or not raw.isdecimal() or len(raw) > 19:
                    raise ValueError
                before = int(raw)
                if not 1 <= before <= 2**63 - 1:
                    raise ValueError
            except (KeyError, ValueError):
                self.error(HTTPStatus.BAD_REQUEST, "invalid_cursor")
                return
        try:
            page = dispatcher.journal.page(dispatcher.project, dispatcher.scope, before)
        except sqlite3.OperationalError:
            self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")
        else:
            self.reply(HTTPStatus.OK, page)

    def observe_handover_activation(self, token):
        dispatcher = self.server.handover_dispatch
        if dispatcher is None or dispatcher.read_session is None:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
            return
        _, role = self.server.current_user(token)
        if not role:
            self.error(HTTPStatus.UNAUTHORIZED, "sign_in_required")
        elif role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
        else:
            body = self.json_body(4096, object_pairs_hook=unique_members)
            if body.keys() != {"transferId"}:
                raise ValueError("invalid_request")
            try:
                result = dispatcher.observe_activation(body["transferId"])
            except DispatchError as error:
                self.error(error.status, str(error))
            else:
                self.reply(HTTPStatus.OK, result)

    def handover_deliveries(self, role):
        dispatcher = self.server.handover_dispatch
        if dispatcher is None:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
        elif role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
        else:
            try:
                deliveries = dispatcher.journal.deliveries(dispatcher.project, dispatcher.scope)
            except sqlite3.OperationalError:
                self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")
            else:
                self.reply(HTTPStatus.OK, {"deliveries": deliveries})

    def observe_handover_delivery(self, token):
        dispatcher = self.server.handover_dispatch
        if dispatcher is None or dispatcher.read_session is None:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
            return
        _, role = self.server.current_user(token)
        if not role:
            self.error(HTTPStatus.UNAUTHORIZED, "sign_in_required")
        elif role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
        else:
            if self.json_body(1024, object_pairs_hook=unique_members):
                raise ValueError("invalid_request")
            try:
                state = dispatcher.observe_delivery()
            except DispatchError as error:
                self.error(error.status, str(error))
            else:
                self.reply(HTTPStatus.OK, state)

    def navigation_query(self, role, source, query):
        navigation = self.server.navigation
        if navigation is None:
            self.error(HTTPStatus.NOT_FOUND, "NOT_FOUND")
            return
        from server.baselines import CatalogError, validation
        try:
            fields = {"project", "package", "revision", "digest", "record" if source else "q"}
            params = parse_qs(query, strict_parsing=True, max_num_fields=len(fields))
            if params.keys() != fields or any(len(values) != 1 for values in params.values()):
                raise ValueError("Expected an exact source context")
            context = {key: value[0] for key, value in params.items()}
            modules = self.server.store.workspace()["modules"]
            result = navigation.read(context, role, modules) if source else navigation.search(context, role, modules)
        except (CatalogError, validation.ContractError) as error:
            if error.code == "DIGEST_MISMATCH":
                self.error(HTTPStatus.CONFLICT, "SOURCE_UNAVAILABLE")
            else:
                self.error(HTTPStatus.NOT_FOUND, "SOURCE_UNAVAILABLE" if error.code == "SOURCE_UNAVAILABLE" else "NOT_FOUND")
        except (OSError, ValueError, TypeError, KeyError):
            self.error(HTTPStatus.BAD_REQUEST, "invalid_request")
        else:
            self.reply(HTTPStatus.OK, result)

    def baseline_command(self, user, role, *, query="", rebuild=False):
        store = self.server.baselines
        if store is None:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
            return
        if rebuild and role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "ACCESS_DENIED")
            return
        from server.baselines import CatalogError, validation
        try:
            if rebuild:
                result = store.rebuild(lambda: self.server.store.role(user) == "coordinator")
                if self.server.navigation is not None and self.server.navigation.index.is_file():
                    self.server.navigation.reload()
            elif query:
                params = parse_qs(query, strict_parsing=True, max_num_fields=2)
                if params.keys() != {"package", "revision"}:
                    raise ValueError("Expected exact baseline package and revision")
                result = store.detail(params["package"][0], params["revision"][0])
            else:
                result = store.list()
        except (CatalogError, validation.ContractError) as error:
            status = {"ACCESS_DENIED": HTTPStatus.FORBIDDEN,
                      "CATALOG_UNAVAILABLE": HTTPStatus.NOT_FOUND,
                      "REVISION_UNAVAILABLE": HTTPStatus.NOT_FOUND}.get(error.code, HTTPStatus.CONFLICT)
            self.error(status, error.code)
        except (OSError, ValueError, TypeError, KeyError):
            self.error(HTTPStatus.BAD_REQUEST, "CATALOG_INVALID")
        else:
            self.reply(HTTPStatus.OK, result)

    def transfer_command(self, user, role, body=None):
        transfer = self.server.transfer
        if transfer is None:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
            return
        if role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "ACCESS_DENIED")
            return
        try:
            result = transfer.catalog(user) if body is None else transfer.command(user, body)
        except transfer.contract_error as error:
            codes = {
                "ACCESS_DENIED": HTTPStatus.FORBIDDEN,
                "IDEMPOTENCY_CONFLICT": HTTPStatus.CONFLICT,
                "STATE_CONFLICT": HTTPStatus.CONFLICT,
                "STALE_REVISION": HTTPStatus.CONFLICT,
                "REVISION_UNAVAILABLE": HTTPStatus.CONFLICT,
            }
            self.reply(codes.get(error.code, HTTPStatus.BAD_REQUEST),
                       {"error": error.code, "locator": error.locator})
        except sqlite3.OperationalError:
            self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")
        else:
            self.reply(HTTPStatus.OK, result)

    def ew02_command(self, role, body=None):
        routes = self.server.ew02
        if routes is None:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
            return
        if body is not None and role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "ACCESS_DENIED")
            return
        try:
            result = routes.catalog() if body is None else routes.verify(body)
        except Ew02Error as error:
            status = {"ROW_NOT_FOUND": HTTPStatus.NOT_FOUND,
                      "RECEIPT_MISMATCH": HTTPStatus.CONFLICT,
                      "ACTIVE_REVISION_MISMATCH": HTTPStatus.CONFLICT,
                      "NO_ACTIVE_REVISION": HTTPStatus.CONFLICT,
                      "LIVE_ENDPOINT_UNAVAILABLE": HTTPStatus.SERVICE_UNAVAILABLE,
                      "LIVE_STATE_INVALID": HTTPStatus.BAD_GATEWAY}.get(error.code, HTTPStatus.BAD_REQUEST)
            self.error(status, error.code)
        else:
            self.reply(HTTPStatus.OK, result)

    def intake_submit(self, kind, body):
        try:
            result = self.server.intake.submit(kind, body)
        except ValueError as error:
            message = str(error)
            status = HTTPStatus.CONFLICT if message == "IDEMPOTENCY_CONFLICT" else HTTPStatus.BAD_REQUEST
            self.error(status, message)
        else:
            self.reply(HTTPStatus.OK, result)

    def intake_assemble(self, body):
        try:
            result = self.server.intake.assemble_e29(
                baseline_id=body.get("baselineId"),
                project_id=body.get("projectId"),
                revision=body.get("revision"),
                refs=body.get("refs"),
            )
        except ValueError as error:
            message = str(error)
            status = (HTTPStatus.CONFLICT
                      if message == "IDEMPOTENCY_CONFLICT" or message.startswith("MISSING_BASELINE_INPUTS:")
                      else HTTPStatus.BAD_REQUEST)
            self.error(status, message)
        else:
            self.reply(HTTPStatus.OK, result)

    def login(self, body, previous):
        user, password = body.get("user"), body.get("password")
        if not isinstance(user, str) or not isinstance(password, str):
            raise ValueError("invalid_request")
        if not self.server.store.authenticate(user, password):
            self.error(HTTPStatus.UNAUTHORIZED, "sign_in_failed")
            return
        token = self.server.start_session(user, previous)
        self.reply(HTTPStatus.OK, {},
                   cookie=f"hub_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_AGE}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=ROOT / ".local/server/hub.sqlite3")
    actions = parser.add_subparsers(dest="command", required=True)
    add = actions.add_parser("add-user")
    add.add_argument("name")
    add.add_argument("role", choices=("reader", "coordinator"))
    serve = actions.add_parser("serve")
    serve.add_argument("--port", type=int, default=8768)
    transfer = serve.add_mutually_exclusive_group()
    transfer.add_argument("--ct3-demo", action="store_true",
                          help="Enable bundled Hub training 0.2.0 transfer routes")
    transfer.add_argument("--ct3-legacy", action="store_true",
                          help="Require the original external CT-3 0.1.0 kit and its published pin")
    serve.add_argument("--baseline-workspace", type=Path,
                       help="Enable the baseline catalog using a rehearsal workspace under Hub/.local")
    serve.add_argument("--ew02-ledger", type=Path,
                       help="Enable the EW-02 training route using a Hub-path ledger under Hub/.local")
    serve.add_argument("--ew02-live-url",
                       help="Live 3D active-revision URL template (use {rowId}); loopback HTTP only")
    serve.add_argument("--ew04-status-ledger", type=Path,
                       help="Enable the EW-04 exchange-status training panel from a Hub/.local ledger")
    serve.add_argument("--handover-registration", type=Path,
                       help="Register a synthetic loopback Handover receiver from a file under Hub/.local")
    args = parser.parse_args()
    database = args.database.resolve()
    if not database.is_relative_to(ROOT / ".local") or database.suffix != ".sqlite3":
        parser.error("Use a SQLite file under Hub/.local")
    database.parent.mkdir(parents=True, exist_ok=True)
    store = Store(database)
    if args.command == "add-user":
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Confirm password: "):
            parser.error("Passwords differ")
        try:
            store.add_user(args.name, args.role, password)
        except sqlite3.IntegrityError:
            parser.error("Account already exists")
        except ValueError as error:
            parser.error(str(error))
        return
    ew02 = args.ew02_ledger.resolve() if args.ew02_ledger is not None else None
    if ew02 is not None and not ew02.is_relative_to(ROOT / ".local"):
        parser.error("Use an EW-02 ledger under Hub/.local")
    if args.ew02_live_url is not None and ew02 is None:
        parser.error("--ew02-live-url requires --ew02-ledger")
    ew04 = args.ew04_status_ledger.resolve() if args.ew04_status_ledger is not None else None
    if ew04 is not None and not ew04.is_relative_to(ROOT / ".local"):
        parser.error("Use an EW-04 exchange-status ledger under Hub/.local")
    registered = args.handover_registration.resolve() if args.handover_registration is not None else None
    if registered is not None and not registered.is_relative_to(ROOT / ".local"):
        parser.error("Use a Handover registration under Hub/.local")
    from server.transfer import HISTORICAL_KIT, TRAINING_KIT
    kit = TRAINING_KIT if args.ct3_demo else HISTORICAL_KIT if args.ct3_legacy else None
    try:
        server = HubServer(store, args.port, transfer_kit=kit, baseline_workspace=args.baseline_workspace,
                           ew02_ledger=ew02, ew02_live_url=args.ew02_live_url,
                           ew02_bearer_token=os.environ.get("EDWALL_EW02_BEARER_TOKEN") or None,
                           ew04_status_ledger=ew04, handover_registration=registered,
                           handover_session=os.environ.get("EDWALL_HANDOVER_SESSION"),
                           handover_read_session=os.environ.get("EDWALL_HANDOVER_READ_SESSION"))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    with server:
        print(f"EDWall Hub Server demonstration · {server.origin}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
