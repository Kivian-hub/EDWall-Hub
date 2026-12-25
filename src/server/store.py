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
    def __init__(self, database):
        self.database = database
        with self.connect() as connection:
            connection.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS users (
                    name TEXT PRIMARY KEY, role TEXT NOT NULL, salt BLOB NOT NULL, secret BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS registry (
                    id INTEGER PRIMARY KEY CHECK (id = 1), revision INTEGER NOT NULL, modules TEXT NOT NULL
                );
                INSERT OR IGNORE INTO registry VALUES (1, 0, '["Standard", "Audit"]');
                CREATE TABLE IF NOT EXISTS operations (
                    actor TEXT NOT NULL, id TEXT NOT NULL, request TEXT NOT NULL,
                    receipt TEXT NOT NULL, PRIMARY KEY (actor, id)
                );
                COMMIT;
            """)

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

    def add_user(self, name, role, password):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,47}", name):
            raise ValueError("Use a 1–48 character account name")
        if role not in ("coordinator", "reader") or not 12 <= len(password) <= 256:
            raise ValueError("Specify a role and a 12–256 character password")
        salt = secrets.token_bytes(16)
        with self.connect() as connection:
            connection.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (name, role, salt, password_key(password, salt)))

    def role(self, user):
        with self.connect() as connection:
            row = connection.execute("SELECT role FROM users WHERE name = ?", (user,)).fetchone()
        return row[0] if row else None

    def authenticate(self, name, password):
        if len(name) > 48 or len(password) > 256:
            return False
        with self.connect() as connection:
            row = connection.execute("SELECT salt, secret FROM users WHERE name = ?", (name,)).fetchone()
        salt, expected = row or (bytes(16), bytes(64))
        return hmac.compare_digest(password_key(password, salt), expected) and row is not None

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

    def register(self, user, request):
        operation = request.get("operation")
        module = request.get("module")
        enabled = request.get("enabled")
        revision = request.get("revision")
        if (not isinstance(operation, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,64}", operation)
                or module not in MODULES or type(enabled) is not bool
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
