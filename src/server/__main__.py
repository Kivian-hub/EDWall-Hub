"""Run the synthetic Hub Server workspace on the local machine."""

import argparse
from base64 import b64encode
from html import escape
from functools import lru_cache
from hashlib import sha256
import getpass
import errno
import json
import os
import secrets
import sqlite3
import sys
import socket
import time
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock, Thread

from server.login_limits import LoginLimits
from urllib.parse import parse_qs, quote, urlsplit

from portable.build import MODULES, ROOT, STATIC_SCRIPTS, render_hub, render_module, style, appearance, workspace_style
from portable.build import SOURCE as PORTABLE
from server.model_route import Ew02Error, Ew02Routes
from server.exchange_status import Ew04Routes
from server.intake import IntakeStore
from server.registered_dispatch import DispatchError, MAX_DISPATCH, unique_members
from server.registered_routes import RegisteredRoutes, open_registration
from server.registered_receipts import RegisteredReceipts
from server.store import Conflict, Forbidden, Store
from server.support import Attempt, registration_scope
from server import assignments
from server.assignment_inventory import PROFILES


SOURCE = Path(__file__).resolve().parent
SESSION_AGE = 8 * 60 * 60
MAX_SESSIONS = 1024


@lru_cache(maxsize=len(STATIC_SCRIPTS) + 1)
def static_asset(path):
    """No workspace, identity or session state may enter this cache."""
    if path == "/assets/workspace.css":
        data, mime = workspace_style().encode(), "text/css"
    elif path in {"/assets/" + name for name in STATIC_SCRIPTS}:
        data, mime = (PORTABLE / path.rsplit("/", 1)[1]).read_bytes(), "text/javascript"
    else:
        raise ValueError("Unknown static resource")
    return data, mime, '"' + sha256(data).hexdigest() + '"'


def assignment_page(user, role):
    parts = ("assigned.js", "visuals.js", "dispatch.js", "report_links.js", "supply_ui.js")
    content = "\n".join(SOURCE.joinpath(item).read_text(encoding="utf-8") for item in parts)
    prefs = appearance()
    digest = b64encode(sha256((prefs + "\n" + content).encode()).digest()).decode("ascii")
    page = SOURCE.joinpath("assigned.html").read_text(encoding="utf-8")
    page = page.replace("@@STYLE@@", style()).replace("@@APPEARANCE@@", prefs)
    page = page.replace("@@SCRIPT@@", content).replace("@@ROLE@@", escape(role))
    return page.replace("@@ACCOUNT@@", escape(user)), "sha256-" + digest


class HubServer(ThreadingHTTPServer):
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")

    daemon_threads = True

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            try:
                request.settimeout(1)
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nRetry-After: 1\r\nContent-Length: 0\r\n\r\n")
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            super().server_bind()
        except OSError as error:
            if error.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise
            raise ValueError("This local port is unavailable. Choose a different port. "
                             "Локальный порт недоступен. Выберите другой порт.") from error

    def __init__(self, store, port, *, organization=None, **options):
        # Bind before any persistent state is created. Keep the socket until shutdown.
        self._slots = BoundedSemaphore(64)
        self.login_limits = LoginLimits()
        super().__init__(("127.0.0.1", port), Handler)
        try:
            if isinstance(store, Path):
                store.parent.mkdir(parents=True, exist_ok=True)
                store = Store(store, organization=organization)
            elif organization is not None and organization != store.organization:
                raise ValueError("The server organization differs from its database")
            self.configure(store, **options)
        except BaseException:
            self.server_close()
            raise

    def configure(self, store, *, transfer_kit=None, baseline_workspace=None, ew02_ledger=None,
                 ew02_live_url=None, ew02_bearer_token=None, ew04_status_ledger=None,
                 handover_registration=None, handover_session=None, handover_read_session=None, handover_sessions=None):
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
        from server.project_hub import configured
        self.project_hub = configured(store.organization, self.server_port)
        self.store = store
        self.intake = IntakeStore(store.database)
        self.handover_dispatch = (open_registration(self.intake, RegisteredReceipts(store),
                                                     handover_registration, handover_session, handover_read_session,
                                                     handover_sessions)
                                  if handover_registration is not None else None)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.support_scope = registration_scope(self.handover_dispatch)
        self.sessions = {}
        self.session_lock = Lock()
        self.assignment_lock = Lock()

    def start_session(self, user, previous, account):
        with self.store.connect() as db:
            row = db.execute("SELECT generation FROM principals WHERE name=?", (user,)).fetchone()
        with self.session_lock:
            now = time.monotonic()
            self.sessions = {key: value for key, value in self.sessions.items() if value[1] > now}
            self.sessions.pop(previous, None)
            while len(self.sessions) >= MAX_SESSIONS:
                oldest = min(self.sessions, key=lambda key: self.sessions[key][1])
                self.sessions.pop(oldest, None)
            token = secrets.token_urlsafe(32)
            self.sessions[token] = (user, now + SESSION_AGE, account, row[0] if row else None)
            return token

    def end_session(self, token):
        with self.session_lock:
            self.sessions.pop(token, None)

    def current_user(self, token):
        with self.session_lock:
            user, expiry, account, _ = self.sessions.get(token, (None, 0, None, None))
            if expiry <= time.monotonic():
                self.sessions.pop(token, None)
                return None, None
        role = self.store.role(user, account=account)
        if not role:
            self.end_session(token)
            return None, None
        return user, role


class Handler(BaseHTTPRequestHandler):
    attempt = None

    def event_reference(self, status, data):
        if self.attempt is None:
            return None
        reason = self.attempt.outcome(status, data)
        if not reason:
            return None
        try:
            user, role = self.server.current_user(self.token())
            if (user, role) != self.actor or not role:
                return None
            return self.server.store.record_event(user, role, self.server.support_scope,
                                                  self.attempt.action, reason, self.attempt.key)
        except (Forbidden, sqlite3.Error):
            # A failed secondary write must never change or repeat a delivery.
            return None

    def support_history(self, user, role, query):
        try:
            if not self.same_account(user, role):
                raise Forbidden
            reference = None
            if query:
                fields = parse_qs(query, strict_parsing=True, keep_blank_values=True, max_num_fields=1)
                if set(fields) != {"reference"}:
                    raise ValueError
                reference, = fields["reference"]
                if len(reference) != 16 or not reference.isascii() or not reference.isdecimal():
                    raise ValueError
            entries = self.server.store.support(user, role, self.server.support_scope, reference)
            if self.server.current_user(self.token()) != (user, role):
                raise Forbidden
        except Forbidden:
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
        except ValueError:
            self.error(HTTPStatus.BAD_REQUEST, "invalid_request")
        except sqlite3.Error:
            self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")
        else:
            self.reply(HTTPStatus.OK, {"entries": entries})

    def assignment(self, user, role):
        routes = self.server.handover_dispatch
        if role != "engineer" or not isinstance(routes, RegisteredRoutes):
            raise Forbidden
        partition = self.server.store.follow_up_partition(user)
        if partition not in routes.partitions:
            raise Forbidden
        return partition

    def handover_assignments(self, user, role):
        try:
            partition = self.assignment(user, role)
            if urlsplit(self.path).query:
                self.error(HTTPStatus.BAD_REQUEST, "invalid_request")
                return
            result = self.server.handover_dispatch.assignments(partition)
            if (self.server.current_user(self.token()) != (user, role)
                    or self.assignment(user, role) != partition):
                raise Forbidden
        except Forbidden:
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
        except DispatchError as error:
            self.error(error.status, str(error))
        except sqlite3.Error:
            self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")
        else:
            self.reply(HTTPStatus.OK, result)

    def same_account(self, user, role):
        organization = quote(self.server.store.organization or "", safe="!~*'()")
        return (self.headers.get_all("X-Hub-Account", [user]) == [user]
                and self.headers.get_all("X-Hub-Role", [role]) == [role]
                and self.headers.get_all("X-Hub-Organization", [organization]) == [organization])

    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self, _format, *_args):
        # URLs may carry context identifiers. Keep them out of access logs.
        return

    def reply(self, status, data, content_type="application/json; charset=utf-8", cookie=None, *, pdf_worker=False, script_digest=None):
        reference = self.event_reference(status, data)
        body = data if isinstance(data, bytes) else (
            data.encode("utf-8") if isinstance(data, str) else json.dumps(data).encode("utf-8"))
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
            if content_type.startswith("text/html") and getattr(self, "allow_preview", False):
                csp += "; img-src data:"
            if pdf_worker:
                csp = csp.replace("style-src 'unsafe-inline'; script-src 'unsafe-inline'",
                                  "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'") + "; worker-src blob:"
            if script_digest:
                csp = csp.replace("script-src 'unsafe-inline'", f"script-src '{script_digest}'")
            self.send_header("Content-Security-Policy", csp)
            self.send_header("Referrer-Policy", "no-referrer")
            if reference:
                self.send_header("X-Hub-Reference", reference)
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            return

    def error(self, status, code):
        self.reply(status, {"error": code})

    def html(self, page, *, pdf_worker=False):
        self.reply(HTTPStatus.OK, page, "text/html; charset=utf-8", pdf_worker=pdf_worker)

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

    def shared_view(self, portfolio, since, user, role, key, account):
        result = portfolio.view(since, user, role, key, account)
        if result is None or self.server.current_user(self.token()) != (user, role):
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
            return
        self.reply(HTTPStatus.OK, result)

    def send_asset(self, path):
        try:
            data, mime, tag = static_asset(path)
        except ValueError:
            return self.error(404, "not_found")
        unchanged = self.headers.get("If-None-Match") == tag
        self.send_response(304 if unchanged else 200)
        self.send_header("Cache-Control", "private, no-cache")
        self.send_header("ETag", tag)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if not unchanged:
            self.wfile.write(data)

    def do_GET(self):
        self.attempt = None
        if not self.permitted_host():
            return
        path = urlsplit(self.path).path
        if path == "/supply-office" and getattr(self.server, "supply_office", None) is not None:
            from server import supply_portal
            self.html(supply_portal.page(self.server.supply_office))
            return
        user, role = self.server.current_user(self.token())
        if not role:
            if path == "/":
                page = SOURCE.joinpath("login.html").read_text(encoding="utf-8")
                self.html(page.replace("@@STYLE@@", style()).replace("@@APPEARANCE@@", appearance()))
            else:
                self.error(HTTPStatus.UNAUTHORIZED, "sign_in_required")
            return
        if role in PROFILES:
            if self.path.split("?", 1)[0] != "/":
                return self.error(403, "forbidden")
            page, digest = assignment_page(user, role)
            self.allow_preview = True
            return self.reply(HTTPStatus.OK, page, "text/html; charset=utf-8", script_digest=digest)
        if path.startswith("/assets/"):
            return self.send_asset(path)
        if path == "/api/support":
            self.support_history(user, role, urlsplit(self.path).query)
            return
        self.actor = (user, role)
        self.attempt = Attempt("GET", path)
        if path.startswith("/api/") and path != "/api/workspace" and not self.same_account(user, role):
            self.attempt = None
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
            return
        if path == "/api/handover/assignments":
            self.handover_assignments(user, role)
            return
        if role == "engineer" and path.startswith("/api/") and path not in ("/api/workspace", "/api/handover/view"):
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
            return
        if path == "/api/shared-project":
            if self.server.project_hub is None or role not in ("coordinator","reader"):
                self.error(HTTPStatus.FORBIDDEN, "forbidden")
                return
            since = parse_qs(urlsplit(self.path).query).get("since", [""])[0]
            key=parse_qs(urlsplit(self.path).query).get("project",[""])[0]
            portfolio = self.server.project_hub
            key_id = self.server.store.full_reader_key(user) if role == "reader" else None
            with portfolio.lock:
                return self.shared_view(portfolio, since, user, role, key, key_id)
        if path == "/api/transfer":
            self.transfer_command(user, role)
            return
        if path == "/api/handover/view":
            try:
                if role == "engineer":
                    self.assignment(user, role)
                if self.server.handover_dispatch is None:
                    self.error(HTTPStatus.NOT_FOUND, "not_found")
                else:
                    self.reply(HTTPStatus.OK, self.server.store.task_view(user))
            except Forbidden:
                self.error(HTTPStatus.FORBIDDEN, "forbidden")
            except sqlite3.OperationalError:
                self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")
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
            if role == "engineer":
                view["modules"] = []
                for item in view["project"]["modules"]:
                    item["demoEntry"] = False
            try:
                assigned = bool(self.assignment(user, role)) if role == "engineer" else False
            except Forbidden:
                assigned = False
            view.update(user=user, role=role, organization=self.server.store.organization,
                        transferEnabled=role == "coordinator" and self.server.transfer is not None,
                        assignmentsEnabled=assigned,
                        handoverReceiptsEnabled=role == "coordinator" and self.server.handover_dispatch is not None,
                        handoverActivationEnabled=role == "coordinator" and self.server.handover_dispatch is not None
                        and self.server.handover_dispatch.can_observe,
                        baselineEnabled=role != "engineer" and self.server.baselines is not None,
                        navigationEnabled=role != "engineer" and self.server.navigation is not None,
                        ew02Enabled=role != "engineer" and self.server.ew02 is not None,
                        ew04Enabled=role != "engineer" and self.server.ew04 is not None)
            if path == "/api/workspace":
                self.reply(HTTPStatus.OK, view)
            else:
                identity = {key: view[key] for key in ("user", "role", "revision", "transferEnabled", "handoverReceiptsEnabled",
                                                      "handoverActivationEnabled", "assignmentsEnabled", "organization",
                                                      "baselineEnabled", "navigationEnabled", "ew02Enabled",
                                                      "ew04Enabled")}
                if self.server.project_hub is not None and role in ("coordinator","reader"):
                    identity["sharedProject"] = True
                self.html(render_hub(view["project"], view["modules"], identity), pdf_worker=True)
            return
        module = path.removeprefix("/").removesuffix(".html")
        if path == f"/{module}.html" and module in MODULES and module in self.server.store.workspace()["modules"]:
            if role == "engineer":
                return self.error(HTTPStatus.FORBIDDEN, "forbidden")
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
        if self.attempt is not None:
            self.attempt.identify(body)
        return body

    def do_POST(self):
        self.attempt = None
        if not self.permitted_host():
            return
        if self.path == "/api/project-sync" and self.server.project_hub is not None:
            return self.server.project_hub.handle(self)
        if self.headers.get_all("Origin") != [self.server.origin]:
            self.error(HTTPStatus.FORBIDDEN, "invalid_origin")
            return
        path = urlsplit(self.path).path
        if path == "/supply-office" and getattr(self.server, "supply_office", None) is not None:
            from server import supply_portal
            supply_portal.action(self, self.server.supply_office)
            return
        try:
            token = self.token()
            if path != "/api/login":
                self.actor = self.server.current_user(token)
                self.attempt = Attempt("POST", path)
                if self.actor[1] and not self.same_account(*self.actor):
                    self.attempt = None
                    raise Forbidden
                if self.actor[1] in PROFILES and path != "/api/logout":
                    self.attempt = None
                    if self.path != "/api/assigned":
                        raise Forbidden
                    limit = 2_097_152 if self.actor[1] == "R11" else 16_384
                    upload = self.actor[1] == "R10" and self.headers.get("X-Hub-Upload") == "passport"
                    body = self.json_body(11_201_536 if upload else limit)
                    if upload and body.get("action") != "supplyReply":
                        raise Forbidden
                    return self.assigned(body, token)
            if path in ("/api/handover/dispatch", "/api/handover/retry"):
                self.dispatch_handover(token, retry=path.endswith("/retry"))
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
            user, role = self.actor
            if not role:
                self.error(HTTPStatus.UNAUTHORIZED, "sign_in_required")
            elif path == "/api/shared-project":
                if role!="coordinator" or not self.server.project_hub:
                    raise Forbidden
                try:
                    self.reply(HTTPStatus.OK,self.server.project_hub.manage(body,self.server.store))
                except OSError:
                    self.error(HTTPStatus.SERVICE_UNAVAILABLE,"workspace_unavailable")
            elif path == "/api/logout":
                self.server.end_session(token)
                self.reply(HTTPStatus.OK, {}, cookie="hub_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")
            elif path == "/api/handover/view" and self.server.handover_dispatch is not None:
                if role == "engineer":
                    self.assignment(user, role)
                self.reply(HTTPStatus.OK, self.server.store.task_view(user, body))
            elif path == "/api/registry":
                self.reply(HTTPStatus.OK, self.server.store.register(user, body, on_replay=self.attempt.replay))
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
        except Forbidden as error:
            self.error(HTTPStatus.FORBIDDEN, "MODULE_DISABLED" if str(error) == "MODULE_DISABLED" else "forbidden")
        except Conflict as error:
            self.error(HTTPStatus.CONFLICT, str(error))
        except sqlite3.OperationalError:
            self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")

    def assigned(self, body, token):
        user, role = self.actor
        # Keep revocation and the last byte of release ordered on this installation.
        with self.server.assignment_lock:
            with self.server.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                identity = assignments.identity(db, user)
                with self.server.session_lock:
                    session = self.server.sessions.get(token)
                    if not session or session[3] != identity[1]:
                        raise Forbidden
                if body.get("action") == "riskPDF":
                    from .risk_pdf import render
                    assignments.allowed(body.keys() == {"action", "generation", "project", "id", "lang"}
                                        and role in {"R05", "R08"})
                    request = dict(body, action="brief")
                    lang = request.pop("lang")
                    view = assignments.command(db, identity, request)
                    try:
                        result = render(view, user, lang, self.server.origin)
                    except (ImportError, OSError, ValueError):
                        return self.error(422, "pdf_unavailable")
                else:
                    result = assignments.command(db, identity, body)
                if self.server.current_user(token) != (user, role):
                    raise Forbidden
            if isinstance(result, bytes):
                self.reply(HTTPStatus.OK, result, "application/pdf")
            else:
                self.reply(HTTPStatus.OK, result)

    def dispatch_handover(self, token, *, retry=False):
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
                if retry:
                    body = self.json_body(1024)
                    if not isinstance(dispatcher, RegisteredRoutes) or body.keys() != {"recipient", "transferId"}:
                        raise ValueError("invalid_request")
                    result = dispatcher.retry(body["recipient"], body["transferId"], on_replay=self.attempt.replay)
                elif isinstance(dispatcher, RegisteredRoutes):
                    result = dispatcher.dispatch(self.json_body(MAX_DISPATCH), on_replay=self.attempt.replay)
                else:
                    result = dispatcher.dispatch(self.json_body(MAX_DISPATCH))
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
            page = dispatcher.page(before)
        except sqlite3.OperationalError:
            self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")
        else:
            self.reply(HTTPStatus.OK, page)

    def observe_handover_activation(self, token):
        dispatcher = self.server.handover_dispatch
        if dispatcher is None or not dispatcher.can_observe:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
            return
        _, role = self.server.current_user(token)
        if not role:
            self.error(HTTPStatus.UNAUTHORIZED, "sign_in_required")
        elif role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
        else:
            body = self.json_body(4096, object_pairs_hook=unique_members)
            routed = isinstance(dispatcher, RegisteredRoutes)
            if body.keys() != ({"transferId", "recipient"} if routed else {"transferId"}):
                raise ValueError("invalid_request")
            try:
                result = (dispatcher.observe_activation(body["transferId"], body["recipient"]) if routed
                          else dispatcher.observe_activation(body["transferId"]))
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
                deliveries = dispatcher.deliveries()
            except sqlite3.OperationalError:
                self.error(HTTPStatus.SERVICE_UNAVAILABLE, "workspace_unavailable")
            else:
                self.reply(HTTPStatus.OK, deliveries)

    def observe_handover_delivery(self, token):
        dispatcher = self.server.handover_dispatch
        if dispatcher is None or not dispatcher.can_observe:
            self.error(HTTPStatus.NOT_FOUND, "not_found")
            return
        _, role = self.server.current_user(token)
        if not role:
            self.error(HTTPStatus.UNAUTHORIZED, "sign_in_required")
        elif role != "coordinator":
            self.error(HTTPStatus.FORBIDDEN, "forbidden")
        else:
            body = self.json_body(1024, object_pairs_hook=unique_members)
            if body and (body.keys() != {"recipient"} or not isinstance(body["recipient"], str)):
                raise ValueError("invalid_request")
            try:
                state = dispatcher.observe_delivery(body.get("recipient"))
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
        if len(user) > 48 or len(password) > 256:
            self.error(HTTPStatus.UNAUTHORIZED, "sign_in_failed")
            return
        admitted, account = self.server.login_limits.check(
            user.strip().casefold(), lambda: self.server.store.authenticated_account(user, password))
        if not admitted:
            self.error(HTTPStatus.TOO_MANY_REQUESTS, "login_paused")
            return
        if account is None:
            self.error(HTTPStatus.UNAUTHORIZED, "sign_in_failed")
            return
        token = self.server.start_session(user, previous, account)
        self.reply(HTTPStatus.OK, {},
                   cookie=f"hub_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_AGE}")


def command_options(arguments):
    """Keep the original server switches working for existing launchers."""
    aliases = {
        "--ct3-demo": "--training-transfers",
        "--ct3-legacy": "--historical-transfers",
        "--ew02-ledger": "--model-ledger",
        "--ew02-live-url": "--model-url",
        "--ew04-status-ledger": "--exchange-ledger",
    }
    options = []
    for index, token in enumerate(arguments):
        if token == "--":
            return options + arguments[index:]
        name, separator, value = token.partition("=")
        options.append(aliases.get(name, name) + separator + value)
    return options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=ROOT / ".local/server/hub.sqlite3")
    parser.add_argument("--organization", help="Exact name for a separate local organization database")
    actions = parser.add_subparsers(dest="command", required=True)
    add = actions.add_parser("add-user")
    add.add_argument("name")
    add.add_argument("role", choices=("reader", "coordinator", "engineer", *PROFILES))
    add.add_argument("--project", help="Registered project for the engineer")
    add.add_argument("--scope", help="Registered project scope for the engineer")
    add.add_argument("--recipient", help="One registered recipient for the engineer")
    stage = actions.add_parser("stage", help="Stage a locally reviewed reference catalog and pending grants")
    stage.add_argument("catalog", type=Path)
    stage.add_argument("--sha256", help="Reviewed catalog checksum. Required for EPC deliveries.")
    revoke = actions.add_parser("revoke-follow-up", help="Remove an engineer's access to assigned documents")
    revoke.add_argument("name")
    serve = actions.add_parser("serve")
    serve.add_argument("--stop-on-eof", action="store_true", help="Stop when the launching process closes standard input")
    serve.add_argument("--port", type=int, default=8768)
    transfer = serve.add_mutually_exclusive_group()
    transfer.add_argument("--training-transfers", action="store_true",
                          help="Enable bundled Hub training 0.2.0 transfer routes")
    transfer.add_argument("--historical-transfers", action="store_true",
                          help="Require the original external transfer kit 0.1.0 and its published checksum")
    serve.add_argument("--baseline-workspace", type=Path,
                       help="Enable the baseline catalog using a rehearsal workspace under Hub/.local")
    serve.add_argument("--model-ledger", type=Path,
                       help="Enable the Standard to 3D training route using a ledger under Hub/.local")
    serve.add_argument("--model-url",
                       help="Check the active 3D revision using a local HTTP URL template with {rowId}")
    serve.add_argument("--exchange-ledger", type=Path,
                       help="Show training exchange status from a ledger under Hub/.local")
    serve.add_argument("--handover-registration", type=Path,
                       help="Register a synthetic loopback Handover receiver from a file under Hub/.local")
    serve.add_argument("--supply-office", type=Path,
                       help="Open the supply workspace for an approved local project")
    args = parser.parse_args(command_options(sys.argv[1:]))
    database = args.database.resolve()
    if not database.is_relative_to(ROOT / ".local") or database.suffix != ".sqlite3":
        parser.error("Use a SQLite file under Hub/.local")
    if args.command == "stage":
        if not database.is_file():
            parser.error("Specify an existing Hub database")
        try:
            from hashlib import sha256
            raw = args.catalog.read_bytes()
            catalog = json.loads(raw, object_pairs_hook=unique_members)
            if args.sha256 is not None or any("epcCase" in r["fields"] for r in catalog["records"]):
                if args.sha256 != sha256(raw).hexdigest():
                    raise ValueError
            print(json.dumps(assignments.stage(Store(database, organization=args.organization), catalog,
                                               previews=args.catalog.parent / "previews")))
        except (Forbidden, Conflict, KeyError, TypeError, ValueError, sqlite3.Error, OSError):
            parser.error("Check the catalog, project, revisions, rights and accounts")
        return
    if args.command == "revoke-follow-up":
        if not database.is_file():
            parser.error("Specify an existing Hub database")
        try:
            Store(database, organization=args.organization).revoke_follow_up(args.name)
        except ValueError as error:
            parser.error(str(error))
        return
    if args.command == "add-user":
        database.parent.mkdir(parents=True, exist_ok=True)
        try:
            store = Store(database, organization=args.organization)
        except ValueError as error:
            parser.error(str(error))
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Confirm password: "):
            parser.error("Passwords differ")
        try:
            store.add_user(args.name, args.role, password, project=args.project, scope=args.scope,
                           recipient=args.recipient)
        except sqlite3.IntegrityError:
            parser.error("Account already exists")
        except ValueError as error:
            parser.error(str(error))
        return
    ew02 = args.model_ledger.resolve() if args.model_ledger is not None else None
    if ew02 is not None and not ew02.is_relative_to(ROOT / ".local"):
        parser.error("Use a Standard to 3D ledger under Hub/.local")
    if args.model_url is not None and ew02 is None:
        parser.error("--model-url requires --model-ledger")
    ew04 = args.exchange_ledger.resolve() if args.exchange_ledger is not None else None
    if ew04 is not None and not ew04.is_relative_to(ROOT / ".local"):
        parser.error("Use an exchange-status ledger under Hub/.local")
    registered = args.handover_registration.resolve() if args.handover_registration is not None else None
    if registered is not None and not registered.is_relative_to(ROOT / ".local"):
        parser.error("Use a Handover registration under Hub/.local")
    from server.transfer import HISTORICAL_KIT, TRAINING_KIT
    kit = TRAINING_KIT if args.training_transfers else HISTORICAL_KIT if args.historical_transfers else None
    try:
        office = None
        if args.supply_office:
            from server import supply_portal
            office = supply_portal.start(ROOT / ".local", args.supply_office)
        server = HubServer(database, args.port, organization=args.organization, transfer_kit=kit,
                           baseline_workspace=args.baseline_workspace,
                           ew02_ledger=ew02, ew02_live_url=args.model_url,
                           ew02_bearer_token=os.environ.get("EDWALL_EW02_BEARER_TOKEN") or None,
                           ew04_status_ledger=ew04, handover_registration=registered,
                           handover_session=os.environ.get("EDWALL_HANDOVER_SESSION"),
                           handover_read_session=os.environ.get("EDWALL_HANDOVER_READ_SESSION"),
                           handover_sessions=os.environ.get("EDWALL_HANDOVER_SESSIONS"))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    with server:
        server.supply_office = office
        if office and office.setup:
            print(json.dumps({"setup": office.setup}), flush=True)
        if args.stop_on_eof:
            def watch_parent():
                while sys.stdin.buffer.read(1):
                    pass
                server.shutdown()
            Thread(target=watch_parent, daemon=True).start()
        print(f"EDWall Hub Server demonstration · {server.origin}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
