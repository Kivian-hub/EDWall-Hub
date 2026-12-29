"""Minimal EW-02 Standard→3D training route for the Hub Server HTTP/UI."""
from __future__ import annotations

import json
import re
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class Ew02Error(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


REQUEST_FIELDS = frozenset({"action", "rowId", "receiptId", "receiptSha256",
                            "activeRevision", "activePackageId", "activeDataDigest"})
REQUIRED_ROW_FIELDS = frozenset({"rowId", "source", "format", "profile", "recipient",
                                  "hubReceiptId", "hubReceiptSha256", "activeRevision",
                                  "activePackageId", "activeDataDigest"})
LIVE_KEYS = ("activeRevision", "activePackageId", "activeDataDigest")
ROW_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]+")
MAX_LIVE_BYTES = 262144


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("HTTP redirects are not permitted")


_OPENER = build_opener(_NoRedirectHandler())


class Ew02Routes:
    """Read the Hub-path ledger and verify a receipt against the live 3D active revision."""

    def __init__(self, ledger_path: Path, live_url_template: str | None = None, *,
                 bearer_token: str | None = None):
        self.path = Path(ledger_path)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ValueError("Standard to 3D ledger is unavailable") from error
        if data.get("schemaVersion") != "ew02-hub-path-ledger-1":
            raise ValueError("Unsupported Standard to 3D ledger")
        rows = data.get("rows")
        if not isinstance(rows, list) or len(rows) != 16:
            raise ValueError("Standard to 3D ledger must contain 16 rows")
        self._rows = {}
        for row in rows:
            if not isinstance(row, dict) or not REQUIRED_ROW_FIELDS <= set(row):
                raise ValueError("Standard to 3D ledger row is incomplete")
            if row["rowId"] in self._rows:
                raise ValueError("Duplicate Standard to 3D row id")
            self._rows[row["rowId"]] = row
        summary = data.get("summary")
        if (not isinstance(summary, dict)
                or type(summary.get("rows")) is not int
                or type(summary.get("hubPass")) is not int):
            raise ValueError("Standard to 3D ledger summary is invalid")
        self._data = data
        self._live_url_template = live_url_template
        self._bearer_token = bearer_token or None
        if live_url_template is not None:
            parsed = urlsplit(live_url_template.replace("{rowId}", "ew02-01"))
            if parsed.scheme not in ("http", "https") or parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
                raise ValueError("Standard to 3D live endpoint must be a loopback HTTP URL")

    def catalog(self):
        return self._data

    def _live_endpoint(self, row_id: str) -> str:
        if self._live_url_template is None:
            raise Ew02Error("LIVE_ENDPOINT_UNAVAILABLE")
        if not isinstance(row_id, str) or not ROW_ID_PATTERN.fullmatch(row_id):
            raise Ew02Error("INVALID_REQUEST")
        return self._live_url_template.replace("{rowId}", row_id.lower())

    def _live_active(self, row_id: str) -> dict:
        url = self._live_endpoint(row_id)
        try:
            headers = {"Accept": "application/json"}
            if self._bearer_token is not None:
                headers["Authorization"] = f"Bearer {self._bearer_token}"
            request = Request(url, headers=headers)
            with _OPENER.open(request, timeout=5) as response:
                if response.status != 200:
                    raise Ew02Error("LIVE_ENDPOINT_UNAVAILABLE")
                raw = response.read(MAX_LIVE_BYTES + 1)
            if len(raw) > MAX_LIVE_BYTES:
                raise Ew02Error("LIVE_STATE_INVALID")
            state = json.loads(raw.decode("utf-8"))
        except Ew02Error:
            raise
        except (OSError, ValueError, TimeoutError, HTTPException):
            raise Ew02Error("LIVE_ENDPOINT_UNAVAILABLE") from None
        if not isinstance(state, dict) or state.get("active") is not True:
            raise Ew02Error("NO_ACTIVE_REVISION")
        if not all(isinstance(state.get(key), str) and state[key] for key in LIVE_KEYS):
            raise Ew02Error("LIVE_STATE_INVALID")
        return state

    def verify(self, request: dict) -> dict:
        if type(request) is not dict or set(request) != REQUEST_FIELDS:
            raise Ew02Error("INVALID_REQUEST")
        if request["action"] != "verify_active_receipt" or not all(
                isinstance(request[key], str) for key in REQUEST_FIELDS - {"action"}):
            raise Ew02Error("INVALID_REQUEST")
        row = self._rows.get(request["rowId"])
        if row is None:
            raise Ew02Error("ROW_NOT_FOUND")
        if (request["receiptId"] != row["hubReceiptId"]
                or request["receiptSha256"] != row["hubReceiptSha256"]):
            raise Ew02Error("RECEIPT_MISMATCH")
        live = self._live_active(row["rowId"])
        if any(request[key] != live[key] or row[key] != live[key] for key in LIVE_KEYS):
            raise Ew02Error("ACTIVE_REVISION_MISMATCH")
        return {"verified": True, "rowId": row["rowId"], "receiptId": row["hubReceiptId"],
                "receiptSha256": row["hubReceiptSha256"], "activeRevision": live["activeRevision"],
                "activePackageId": live["activePackageId"], "activeDataDigest": live["activeDataDigest"],
                "verifiedAgainst": "live-3d", "liveEndpoint": self._live_endpoint(row["rowId"]),
                "scope": "training-structural"}
