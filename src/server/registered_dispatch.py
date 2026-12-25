"""Stage a package at an operator-registered Handover loopback receiver."""

from datetime import datetime
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException
import json
import re

from server.registered_receipts import ReceiptConflict

MAX_DISPATCH = 8 * 1024 * 1024
MAX_RESPONSE = 16 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
SHA = re.compile(r"[0-9a-f]{64}")
FLOWS = {"E04": ("E25", "standard", "edwall-standard"),
         "E16": ("E26", "validated", "edwall-audit"),
         "E17": ("E27", "model-release", "edwall-3d")}


class DispatchError(ValueError):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status


def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def unique_members(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON member")
    return result


class RegisteredDispatch:
    def __init__(self, registry, journal, path, session):
        with path.open("rb") as source:
            raw = source.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError("Handover registration exceeds size limit")
        config = json.loads(raw)
        if (type(config) is not dict or config.keys() != {"schema", "origin", "projectId", "scope", "policySha256"}
                or config["schema"] != "hub-handover-registration/1" or not matches(ID, config["projectId"])
                or not isinstance(config["scope"], str) or not config["scope"].strip()
                or not matches(SHA, config["policySha256"])):
            raise ValueError("Invalid Handover registration")
        origin = config["origin"]
        match = re.fullmatch(r"http://127.0.0.1:([1-9][0-9]{0,4})", origin) if isinstance(origin, str) else None
        if not match or int(match[1]) > 65535:
            raise ValueError("Handover registration requires a literal IPv4 loopback origin")
        if not matches(re.compile(r"[A-Za-z0-9_-]{24,256}"), session):
            raise ValueError("EDWALL_HANDOVER_SESSION must contain a Handover session token")
        self.registry = registry
        self.journal = journal
        self.port = int(match[1])
        self.origin = origin
        self.session = session
        self.project = config["projectId"]
        self.scope = config["scope"]
        self.policy_digest = config["policySha256"]

    def receive(self, method, body=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, "/receive", body=body,
                               headers={"Origin": self.origin, "Content-Type": "application/json",
                                        "Cookie": "ew05_session=" + self.session})
            reply = connection.getresponse()
            raw = reply.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise DispatchError(HTTPStatus.BAD_GATEWAY, "receiver_response_too_large")
            value = json.loads(raw)
            if type(value) is not dict:
                raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_receiver_response")
            return reply.status, value
        except (OSError, HTTPException, ValueError, RecursionError) as error:
            if isinstance(error, DispatchError):
                raise
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "receiver_unavailable") from error
        finally:
            connection.close()

    def dispatch(self, body):
        keys = {"projectId", "baselineId", "baselineRevision", "baselineSha256", "purpose",
                "reference", "transferId", "requestId", "envelope", "parents"}
        if body.keys() != keys or not all(matches(ID, body[k]) for k in
                ("projectId", "baselineId", "baselineRevision", "purpose", "transferId", "requestId")):
            raise DispatchError(HTTPStatus.BAD_REQUEST, "invalid_dispatch")
        flow = FLOWS.get(body["purpose"])
        if (body["projectId"] != self.project or flow is None or not matches(SHA, body["baselineSha256"])):
            raise DispatchError(HTTPStatus.BAD_REQUEST, "invalid_dispatch_scope")
        baseline = self.registry.baseline(self.project, body["baselineId"], body["baselineRevision"])
        if baseline is None or baseline["sha256"] != body["baselineSha256"]:
            raise DispatchError(HTTPStatus.CONFLICT, "baseline_pin_mismatch")
        inventory_kind, kind, producer = flow
        record = baseline["inputs"].get(inventory_kind)
        if record is None or record["producer"] != producer:
            raise DispatchError(HTTPStatus.CONFLICT, "publication_not_in_baseline")
        expected = {"projectId": self.project, "packageId": record["packageId"], "revision": record["revision"],
                    "kind": kind, "manifestSha256": record["sha256"]}
        if body["reference"] != expected:
            raise DispatchError(HTTPStatus.CONFLICT, "publication_pin_mismatch")
        context = {
            "baseline": {"id": body["baselineId"], "revision": body["baselineRevision"],
                         "sha256": body["baselineSha256"]},
            "purpose": body["purpose"], "reference": expected, "producer": producer,
        }
        try:
            self.journal.check(self.project, self.scope, body["transferId"], context)
        except ReceiptConflict as error:
            raise DispatchError(HTTPStatus.CONFLICT, str(error)) from error
        envelope = {k: body[k] for k in ("purpose", "reference", "transferId", "requestId", "envelope", "parents")}
        wire = json.dumps(envelope, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        if len(wire) > MAX_DISPATCH:
            raise DispatchError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "dispatch_too_large")
        status, descriptor = self.receive("GET")
        if status != HTTPStatus.OK or descriptor != {
                "schema": "handover-local-receive/1", "projectId": self.project, "scope": self.scope,
                "policySha256": self.policy_digest, "syntheticOnly": True}:
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "receiver_registration_mismatch")
        status, receipt = self.receive("POST", wire)
        if status != HTTPStatus.OK:
            if status in (400, 404, 409, 413):
                error = receipt.get("error")
                code = error if matches(ID, error) else "invalid_package"
                raise DispatchError(status, "receiver_" + code)
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "receiver_rejected_dispatch")
        required = {"protocolVersion": "0.1.0", "status": "staged", "slot": body["purpose"], "projectId": self.project,
                    "recipientId": "Handover", "reference": expected, "transferId": body["transferId"]}
        if (receipt.keys() != {*required, "requestId", "actorId", "recordedAt"}
                or any(receipt.get(k) != v for k, v in required.items())
                or not matches(ID, receipt["requestId"]) or not isinstance(receipt["actorId"], str)
                or not 0 < len(receipt["actorId"].strip()) <= 80
                or not isinstance(receipt["recordedAt"], str)):
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_receiver_receipt")
        try:
            stamp = datetime.strptime(receipt["recordedAt"], "%Y-%m-%dT%H:%M:%SZ")
            if stamp.strftime("%Y-%m-%dT%H:%M:%SZ") != receipt["recordedAt"]:
                raise ValueError("invalid receipt timestamp")
        except ValueError as error:
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_receiver_receipt") from error
        try:
            self.journal.record(self.project, self.scope, body["transferId"], context, self.policy_digest, receipt)
        except ReceiptConflict as error:
            raise DispatchError(HTTPStatus.CONFLICT, str(error)) from error
        return receipt
