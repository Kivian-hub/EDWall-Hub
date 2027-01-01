"""Hub-owned registry and account storage for the Server demonstration."""

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from portable.build import MODULES, sample_project


class Conflict(Exception):
    pass


class Forbidden(Exception):
    pass


def password_key(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)


class Store:
    def __init__(self, database, *, organization=None):
        if organization is not None and (not isinstance(organization, str) or not 1 <= len(organization) <= 96
                                         or organization.strip() != organization or not organization.isprintable()):
            raise ValueError("Specify the exact organization name, up to 96 printable characters")
        self.database = database
        self.organization = organization
        # Bind a new file exactly once. Never relabel an existing unnamed workspace.
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "workspace_owner" not in tables:
                if tables and organization is not None:
                    raise ValueError("Use a new database for a named organization")
                connection.execute("CREATE TABLE workspace_owner (id INTEGER PRIMARY KEY CHECK (id=1), name TEXT)")
                connection.execute("INSERT INTO workspace_owner VALUES (1, ?)", (organization,))
            if connection.execute("SELECT name FROM workspace_owner WHERE id=1").fetchone() != (organization,):
                raise ValueError("This database belongs to a different organization. Check the database and name.")
        with self.connect() as connection:
            connection.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS users (
                    name TEXT PRIMARY KEY, role TEXT NOT NULL, salt BLOB NOT NULL, secret BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS task_views (
                    account TEXT PRIMARY KEY REFERENCES users(name), preferences TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS follow_up_access (
                    account TEXT PRIMARY KEY, partition TEXT NOT NULL, account_key TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS registry (
                    id INTEGER PRIMARY KEY CHECK (id = 1), revision INTEGER NOT NULL, modules TEXT NOT NULL
                );
                INSERT OR IGNORE INTO registry VALUES (1, 0, '["Standard", "Audit"]');
                CREATE TABLE IF NOT EXISTS operations (
                    actor TEXT NOT NULL, id TEXT NOT NULL, request TEXT NOT NULL,
                    receipt TEXT NOT NULL, PRIMARY KEY (actor, id)
                );
                CREATE TABLE IF NOT EXISTS support_events (
                    owner TEXT NOT NULL, reference TEXT PRIMARY KEY, operation TEXT NOT NULL,
                    at TEXT NOT NULL, action TEXT NOT NULL, reason TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS support_owner ON support_events(owner);
                COMMIT;
            """)

        from .assignments import initialize
        initialize(self)

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.database, timeout=5)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def add_user(self, name, role, password, *, project=None, scope=None, recipient=None):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,47}", name):
            raise ValueError("Use a 1–48 character account name")
        from .assignment_inventory import PROFILES
        if role not in ("coordinator", "reader", "engineer", *PROFILES) or not 12 <= len(password) <= 256:
            raise ValueError("Specify a role and a 12–256 character password")
        assignment = (project, scope, recipient)
        if role != "engineer" and any(field is not None for field in assignment):
            raise ValueError("Only the engineer role uses a follow-up assignment")
        salt = secrets.token_bytes(16)
        secret = password_key(password, salt)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (name, role, salt, secret))
            if role in PROFILES:
                connection.execute("INSERT OR REPLACE INTO principals VALUES(?,?,1)", (name, secrets.token_hex(16)))
            connection.execute("DELETE FROM task_views WHERE account=?", (name,))
            connection.execute("DELETE FROM follow_up_access WHERE account=?", (name,))
            if role == "engineer":
                known = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='registered_routes'")
                if not known.fetchone() or not all(assignment):
                    raise ValueError("Specify a registered project, scope and recipient for this engineer")
                row = connection.execute("""SELECT partition FROM registered_routes
                                             WHERE project=? AND scope=? AND recipient=?""", assignment).fetchone()
                if not row:
                    raise ValueError("Unknown recipient in this project and scope")
                binding = self._audience(connection, name, role, [row[0]])
                connection.execute("INSERT INTO follow_up_access VALUES (?,?,?)", (name, row[0], binding))

    def follow_up_partition(self, user):
        with self.connect() as db:
            db.execute("BEGIN")
            return self._assignment(db, user)

    def _assignment(self, db, user):
        row = db.execute("SELECT partition, account_key FROM follow_up_access WHERE account=?", (user,)).fetchone()
        if row and self._audience(db, user, "engineer", [row[0]]) == row[1]:
            return row[0]
        raise Forbidden

    def revoke_follow_up(self, user):
        with self.connect() as db:
            if db.execute("DELETE FROM follow_up_access WHERE account=?", (user,)).rowcount != 1:
                raise ValueError("No follow-up assignment for this account")

    def role(self, user, *, account=None):
        with self.connect() as connection:
            row = connection.execute("SELECT role FROM users WHERE name=? AND (? IS NULL OR salt=?)",
                                     (user, account, account)).fetchone()
        return row[0] if row else None

    def full_reader_key(self, user):
        with self.connect() as db:
            row = db.execute("SELECT salt FROM users WHERE name=? AND role='reader'", (user,)).fetchone()
        return hmac.digest(row[0], b"full reader", "sha256").hex() if row else None

    def authenticate(self, name, password):
        return self.authenticated_account(name, password) is not None

    def authenticated_account(self, name, password):
        if len(name) > 48 or len(password) > 256:
            return None
        with self.connect() as connection:
            row = connection.execute("SELECT salt, secret FROM users WHERE name = ?", (name,)).fetchone()
        salt, expected = row or (bytes(16), bytes(64))
        if hmac.compare_digest(password_key(password, salt), expected) and row is not None:
            return salt
        return None

    @staticmethod
    def registry(connection):
        revision, modules = connection.execute("SELECT revision, modules FROM registry WHERE id = 1").fetchone()
        return revision, json.loads(modules)

    def workspace(self):
        with self.connect() as connection:
            revision, modules = self.registry(connection)
        data = sample_project(modules)
        for module in data["modules"]:
            module["edition"] = "Server"
        return {"revision": revision, "modules": modules, "project": data}

    def task_view(self, user, settings=None):
        """User preferences contain no project, recipient, query, draft or record identifiers."""
        default = {"version": 1, "filter": "all", "first": "action"}

        def valid(data):
            return (type(data) is dict and data.keys() == default.keys() and type(data["version"]) is int
                    and data["version"] == 1 and data["filter"] in ("all", "overdue", "blocked", "waiting")
                    and data["first"] in ("action", "recipient", "due"))

        with self.connect() as connection:
            if settings is not None:
                connection.execute("BEGIN IMMEDIATE")
            account = connection.execute("SELECT role FROM users WHERE name=?", (user,)).fetchone()
            if account not in (("coordinator",), ("engineer",)):
                raise Forbidden
            if account == ("engineer",):
                self._assignment(connection, user)
            if settings is not None:
                if not valid(settings):
                    raise ValueError("invalid_view")
                connection.execute("""INSERT INTO task_views VALUES (?,?)
                                      ON CONFLICT(account) DO UPDATE SET preferences=excluded.preferences""",
                                   (user, json.dumps(settings)))
                return settings
            row = connection.execute("SELECT preferences FROM task_views WHERE account=?", (user,)).fetchone()
            try:
                data = json.loads(row[0]) if row else default
            except ValueError:
                return default
            return data if valid(data) else default

    @staticmethod
    def _audience(db, user, role, scope):
        account = db.execute("SELECT role, salt FROM users WHERE name=?", (user,)).fetchone()
        if not account or role not in ("reader", "coordinator", "engineer") or account[0] != role:
            raise Forbidden
        # Bind to this particular account, including after removal and recreation.
        label = json.dumps(["support", user, role, scope]).encode()
        return hmac.digest(account[1], label, "sha256").hex()

    def record_event(self, user, role, scope, action, reason, key):
        """Only fixed categories and opaque local references enter the journal."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            owner = self._audience(db, user, role, scope)
            reference = f"{secrets.randbelow(10**16):016d}"
            operation = reference
            if key is not None:
                tag = hmac.digest(bytes.fromhex(owner), key.encode("ascii"), "sha256")
                operation = f"{int.from_bytes(tag) % 10**16:016d}"
            at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            db.execute("INSERT INTO support_events VALUES (?,?,?,?,?,?)",
                       (owner, reference, operation, at, action, reason))
            db.execute("""DELETE FROM support_events WHERE rowid IN
                          (SELECT rowid FROM support_events WHERE owner=? ORDER BY rowid DESC LIMIT -1 OFFSET 200)""",
                       (owner,))
        return reference

    def support(self, user, role, scope, reference=None):
        with self.connect() as db:
            db.execute("BEGIN")
            owner = self._audience(db, user, role, scope)
            rows = db.execute("""SELECT reference, operation, at, action, reason FROM support_events
                                 WHERE owner=? AND (? IS NULL OR reference=?) ORDER BY rowid DESC""",
                              (owner, reference, reference))
            return [dict(reference=ref, operation=op, at=at, action=action, reason=reason)
                    for ref, op, at, action, reason in rows]

    def register(self, user, request, *, on_replay=None):
        operation = request.get("operation")
        module = request.get("module")
        enabled = request.get("enabled")
        revision = request.get("revision")
        if (not isinstance(operation, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,64}", operation)
                or not isinstance(module, str) or module not in MODULES or type(enabled) is not bool
                or type(revision) is not int or not 0 <= revision <= 2**53 - 1
                or request.keys() != {"operation", "module", "enabled", "revision"}):
            raise ValueError("invalid_request")
        encoded = json.dumps(request, sort_keys=True)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            account = connection.execute("SELECT role FROM users WHERE name = ?", (user,)).fetchone()
            if account != ("coordinator",):
                raise Forbidden
            previous = connection.execute(
                "SELECT request, receipt FROM operations WHERE actor = ? AND id = ?", (user, operation)
            ).fetchone()
            if previous:
                if previous[0] != encoded:
                    raise Conflict("operation_conflict")
                if on_replay:
                    on_replay()
                return json.loads(previous[1])
            current, modules = self.registry(connection)
            if current != revision:
                raise Conflict("revision_conflict")
            selected = set(modules)
            if enabled:
                selected.add(module)
            else:
                selected.discard(module)
            receipt = {
                "operation": operation, "revision": current + 1, "actor": user, "module": module,
                "enabled": enabled, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")
            }
            connection.execute("UPDATE registry SET revision = ?, modules = ? WHERE id = 1",
                               (receipt["revision"], json.dumps([name for name in MODULES if name in selected])))
            connection.execute("INSERT INTO operations VALUES (?, ?, ?, ?)",
                               (user, operation, encoded, json.dumps(receipt)))
            return receipt
