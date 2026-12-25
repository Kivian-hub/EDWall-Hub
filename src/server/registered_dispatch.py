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
SESSION = re.compile(r"[A-Za-z0-9_-]{24,256}")
MAX_GENERATION = 2**53 - 1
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


def valid_receipt(value, required, extra=()):
    if (type(value) is not dict or value.keys() != {*required, *extra, "requestId", "actorId", "recordedAt"}
            or any(value[key] != wanted for key, wanted in required.items())
            or not matches(ID, value["requestId"]) or not isinstance(value["actorId"], str)
            or not value["actorId"].strip() or len(value["actorId"]) > 80
            or not isinstance(value["recordedAt"], str)):
        return False
    try:
        stamp = datetime.strptime(value["recordedAt"], "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return stamp.strftime("%Y-%m-%dT%H:%M:%SZ") == value["recordedAt"]


class RegisteredDispatch:
    def __init__(self, registry, journal, path, session, read_session=None):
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
        if not matches(SESSION, session):
            raise ValueError("EDWALL_HANDOVER_SESSION must contain a Handover session token")
        if read_session is not None and (not matches(SESSION, read_session) or read_session == session):
            raise ValueError("EDWALL_HANDOVER_READ_SESSION needs a separate Handover status session token")
        self.registry = registry
        self.journal = journal
        self.port = int(match[1])
        self.origin = origin
        self.session = session
        self.read_session = read_session
        self.project = config["projectId"]
        self.scope = config["scope"]
        self.policy_digest = config["policySha256"]

    def receive(self, method, body=None, *, path="/receive", session=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body=body,
                               headers={"Origin": self.origin, "Content-Type": "application/json",
                                        "Cookie": "ew05_session=" + (session if session is not None else self.session)})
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

    def check_descriptor(self, status, descriptor):
        if status != HTTPStatus.OK or descriptor != {
                "schema": "handover-local-receive/1", "projectId": self.project, "scope": self.scope,
                "policySha256": self.policy_digest, "syntheticOnly": True}:
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "receiver_registration_mismatch")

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
        self.check_descriptor(*self.receive("GET"))
        status, receipt = self.receive("POST", wire)
        if status != HTTPStatus.OK:
            if status in (400, 404, 409, 413):
                error = receipt.get("error")
                code = error if matches(ID, error) else "invalid_package"
                raise DispatchError(status, "receiver_" + code)
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "receiver_rejected_dispatch")
        required = {"protocolVersion": "0.1.0", "status": "staged", "slot": body["purpose"], "projectId": self.project,
                    "recipientId": "Handover", "reference": expected, "transferId": body["transferId"]}
        if not valid_receipt(receipt, required):
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_receiver_receipt")
        try:
            self.journal.record(self.project, self.scope, body["transferId"], context, self.policy_digest, receipt)
        except ReceiptConflict as error:
            raise DispatchError(HTTPStatus.CONFLICT, str(error)) from error
        return receipt

    def observe_activation(self, transfer_id):
        if self.read_session is None:
            raise DispatchError(HTTPStatus.NOT_FOUND, "activation_observation_disabled")
        if not matches(ID, transfer_id):
            raise DispatchError(HTTPStatus.BAD_REQUEST, "invalid_transfer_id")
        recorded = self.journal.staged(self.project, self.scope, transfer_id)
        if recorded is None:
            raise DispatchError(HTTPStatus.NOT_FOUND, "transfer_not_in_journal")
        sequence, staged, applied = recorded
        connection = {"path": "/receive/status", "session": self.read_session}
        self.check_descriptor(*self.receive("GET", **connection))
        request = {"transferId": transfer_id, "reference": staged["reference"], "purpose": staged["slot"]}
        status, view = self.receive("POST", json.dumps(request).encode(), **connection)
        if status != HTTPStatus.OK:
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "activation_observation_unavailable")
        if view.get("status") == "staged" and "receipt" in view and view["receipt"] is None:
            if applied:
                raise DispatchError(HTTPStatus.CONFLICT, "activation_receipt_conflict")
            return {"state": "staged"}
        active = view.get("receipt")
        required = {key: staged[key] for key in ("protocolVersion", "projectId", "recipientId",
                                                 "slot", "transferId", "reference")}
        required.update(status="applied", current=staged["reference"])
        if (view.get("status") != "applied"
                or not valid_receipt(active, required, ("generation", "operationId", "previous"))
                or not matches(ID, active["operationId"]) or type(active["generation"]) is not int
                or not 1 <= active["generation"] <= MAX_GENERATION
                or not self.valid_previous(active["previous"], staged["reference"], active["generation"])):
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_activation_receipt")
        try:
            observation = self.journal.record_activation(sequence, self.policy_digest, active)
        except ReceiptConflict as error:
            raise DispatchError(HTTPStatus.CONFLICT, str(error)) from error
        return {"state": "applied", "activation": observation}

    @staticmethod
    def valid_previous(previous, current, generation):
        if generation == 1:
            return previous is None
        return (type(previous) is dict and previous.keys() == current.keys()
                and previous["projectId"] == current["projectId"] and previous["kind"] == current["kind"]
                and matches(ID, previous["packageId"]) and matches(ID, previous["revision"])
                and matches(SHA, previous["manifestSha256"]))
