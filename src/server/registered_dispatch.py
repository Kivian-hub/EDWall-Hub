"""Stage a package at an operator-registered Handover loopback receiver."""

from datetime import datetime
from hashlib import sha256
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException
import json
import re

from server.registered_receipts import ReceiptConflict, canonical

MAX_DISPATCH = 8 * 1024 * 1024
MAX_RESPONSE = 16 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
SHA = re.compile(r"[0-9a-f]{64}")
SESSION = re.compile(r"[A-Za-z0-9_-]{24,256}")
MAX_GENERATION = 2**53 - 1
MAX_DELIVERY_RESPONSE = 256 * 1024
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
                or not utc(value["recordedAt"])):
        return False
    return True


def utc(value):
    if not isinstance(value, str):
        return False
    try:
        stamp = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return stamp.strftime("%Y-%m-%dT%H:%M:%SZ") == value


def registration(path):
    if not isinstance(path, dict):
        with path.open("rb") as source:
            raw = source.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError("Handover registration exceeds size limit")
        return json.loads(raw, object_pairs_hook=unique_members)
    return path


class RegisteredDispatch:
    def __init__(self, registry, journal, path, session, read_session=None, *, journal_key=None):
        config = registration(path)
        fields = {"schema", "origin", "projectId", "scope", "policySha256"}
        if type(config) is not dict or config.get("schema") not in (
                "hub-handover-registration/1", "hub-handover-registration/2"):
            raise ValueError("Invalid Handover registration")
        self.recipients = ()
        if config["schema"] == "hub-handover-registration/2":
            fields.add("recipients")
            addresses = config.get("recipients")
            if (type(addresses) is not list or not 1 <= len(addresses) <= 16
                    or not all(matches(ID, name) for name in addresses) or len(set(addresses)) != len(addresses)):
                raise ValueError("Invalid recipients in Handover registration")
            self.recipients = tuple(addresses)
        if (config.keys() != fields or not matches(ID, config["projectId"])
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
        self.journal_key = journal_key or self.project
        self.scope = config["scope"]
        self.policy_digest = config["policySha256"]

    def receive(self, method, body=None, *, path="/receive", session=None, limit=MAX_RESPONSE):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body=body,
                               headers={"Origin": self.origin, "Content-Type": "application/json",
                                        "Cookie": "ew05_session=" + (session if session is not None else self.session)})
            reply = connection.getresponse()
            raw = reply.read(limit + 1)
            if len(raw) > limit:
                raise DispatchError(HTTPStatus.BAD_GATEWAY, "receiver_response_too_large")
            value = json.loads(raw, object_pairs_hook=unique_members)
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
        if status in (401, 403):
            raise DispatchError(HTTPStatus.FORBIDDEN, "receiver_access_denied")
        schema = descriptor.get("schema")
        if status != HTTPStatus.OK or schema not in ("handover-local-receive/1", "handover-local-receive/2") or descriptor != {
                "schema": schema, "projectId": self.project, "scope": self.scope,
                "policySha256": self.policy_digest, "syntheticOnly": True}:
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "receiver_registration_mismatch")

    @property
    def can_observe(self):
        return self.read_session is not None

    def page(self, before):
        return self.journal.page(self.journal_key, self.scope, before)

    def deliveries(self):
        return {"deliveries": self.journal.deliveries(self.journal_key, self.scope)}

    def prepare(self, body):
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
            self.journal.check(self.journal_key, self.scope, body["transferId"], context)
        except ReceiptConflict as error:
            raise DispatchError(HTTPStatus.CONFLICT, str(error)) from error
        envelope = {k: body[k] for k in ("purpose", "reference", "transferId", "requestId", "envelope", "parents")}
        wire = json.dumps(envelope, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        if len(wire) > MAX_DISPATCH:
            raise DispatchError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "dispatch_too_large")
        return context, wire

    def dispatch(self, body):
        context, wire = self.prepare(body)
        expected = context["reference"]
        self.check_descriptor(*self.receive("GET"))
        status, receipt = self.receive("POST", wire)
        if status != HTTPStatus.OK:
            if status in (401, 403):
                raise DispatchError(403, "receiver_access_denied")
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
            self.journal.record(self.journal_key, self.scope, body["transferId"], context, self.policy_digest, receipt)
        except ReceiptConflict as error:
            raise DispatchError(HTTPStatus.CONFLICT, str(error)) from error
        return receipt

    def observe_activation(self, transfer_id):
        if self.read_session is None:
            raise DispatchError(HTTPStatus.NOT_FOUND, "activation_observation_disabled")
        if not matches(ID, transfer_id):
            raise DispatchError(HTTPStatus.BAD_REQUEST, "invalid_transfer_id")
        recorded = self.journal.staged(self.journal_key, self.scope, transfer_id)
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

    def observe_delivery(self, recipient=None, *, on_issue=None):
        if recipient is not None and recipient not in self.recipients:
            raise DispatchError(HTTPStatus.BAD_REQUEST, "unregistered_recipient")
        if self.read_session is None:
            raise DispatchError(HTTPStatus.NOT_FOUND, "delivery_observation_disabled")
        self.check_descriptor(*self.receive("GET", path="/receive/status", session=self.read_session))
        if self.recipients:
            states = {}
            for name in ((recipient,) if recipient else self.recipients):
                try:
                    status, view = self.receive("GET", path="/delivery?recipient=" + name,
                                                session=self.read_session, limit=MAX_DELIVERY_RESPONSE)
                    if status in (401, 403) and self.journal_key != self.project:
                        raise DispatchError(403, "receiver_access_denied")
                    if status != HTTPStatus.OK:
                        states[name] = "unavailable"
                        continue
                    states[name] = self.reconcile_recipient(view, name)
                    if states[name] == "issued" and on_issue:
                        on_issue(view)
                except DispatchError as error:
                    if str(error) != "receiver_unavailable":
                        raise
                    states[name] = "unavailable"
            return {"recipients": states}
        status, view = self.receive("GET", path="/delivery", session=self.read_session, limit=MAX_DELIVERY_RESPONSE)
        if status != HTTPStatus.OK or view.keys() != {"schema", "issue", "decision"} or (
                view["schema"] != "handover-local-delivery/1"):
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "delivery_observation_unavailable")
        issue, decision = view["issue"], view["decision"]
        if issue is None and decision is None:
            return {"state": "awaiting_issue"}
        self.check_issue(issue)
        if decision is not None:
            self.check_customer_response(decision, issue["release"])
        try:
            self.journal.record_delivery(self.journal_key, self.scope, issue, decision)
        except ReceiptConflict as error:
            raise DispatchError(HTTPStatus.CONFLICT, str(error)) from error
        return {"state": "issued" if decision is None else "customer_response"}

    def reconcile_recipient(self, view, name):
        from server.registered_history import verified_history
        try:
            history = verified_history(self, view, name)
            if not history:
                known = self.journal.deliveries(self.journal_key, self.scope)
                if any(item["issue"]["release"]["recipientId"] == name for item in known):
                    raise ReceiptConflict("delivery_history_conflict")
                return "awaiting_issue"
            self.journal.record_chain(self.journal_key, self.scope, history)
        except ReceiptConflict as error:
            raise DispatchError(HTTPStatus.CONFLICT, str(error)) from error
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError, IndexError) as error:
            if isinstance(error, DispatchError):
                raise
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_delivery_history") from error
        if view["issue"] is None:
            return "awaiting_issue"
        if view["withdrawn"]:
            return "withdrawn"
        return "issued" if view["decision"] is None else "customer_response"

    def check_issue(self, issue, *, versioned=False):
        extra = {"documents", "previousPackageSha256"} if versioned else set()
        if (type(issue) is not dict or issue.keys() != {"release", "inputs", "baselineSha256", "archiveSha256",
                                                      "assessmentSha256", "policySha256", "issuedAt", "issuerId",
                                                      "deliveryStatus", *extra}
                or issue["policySha256"] != self.policy_digest or not utc(issue["issuedAt"])
                or not isinstance(issue["issuerId"], str) or not 0 < len(issue["issuerId"].strip()) <= 80
                or not all(matches(SHA, issue[field]) for field in ("baselineSha256", "archiveSha256",
                                                                   "assessmentSha256"))):
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_delivery_issue")
        release = issue["release"]
        release_fields = {"purpose", "releaseId", "releaseRevision", "baselineId", "baselineRevision",
                          "recipientId", "scope", "items", "files", "exceptions", "packageSha256"}
        if (type(release) is not dict or release.keys() != release_fields or release["purpose"] != "E20"
                or not all(matches(ID, release[k]) for k in ("releaseId", "releaseRevision", "baselineId",
                                                            "baselineRevision", "recipientId"))
                or type(release["scope"]) is not dict or release["scope"].get("projectId") != self.project
                or release["scope"].get("scopeId") != self.scope or release["scope"].get("synthetic") is not True
                or release["scope"].get("recipientId") != release["recipientId"]
                or not all(isinstance(release[k], list) for k in ("items", "files", "exceptions"))):
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_delivery_release")
        manifest = {key: value for key, value in release.items() if key != "packageSha256"}
        if sha256(canonical(manifest).encode()).hexdigest() != release["packageSha256"]:
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "delivery_package_pin_mismatch")
        self.check_e30(issue["deliveryStatus"], release, "prepared", issue["archiveSha256"],
                       "E20-ISSUE", issue["issuedAt"], versioned=versioned)
        baseline = self.registry.baseline(self.project, release["baselineId"], release["baselineRevision"])
        if baseline is None or baseline["sha256"] != issue["baselineSha256"]:
            raise DispatchError(HTTPStatus.CONFLICT, "delivery_baseline_pin_mismatch")
        pins = {}
        for flow, (inventory, kind, producer) in FLOWS.items():
            entry = baseline["inputs"].get(inventory)
            if entry is None or entry["producer"] != producer:
                raise DispatchError(HTTPStatus.CONFLICT, "delivery_publication_missing")
            pins[flow] = {"projectId": self.project, "packageId": entry["packageId"], "revision": entry["revision"],
                          "kind": kind, "manifestSha256": entry["sha256"]}
        if issue["inputs"] != pins or not self.journal.has_activations(self.journal_key, self.scope, pins):
            raise DispatchError(HTTPStatus.CONFLICT, "delivery_activations_unverified")

    @staticmethod
    def check_customer_response(decision, release, *, versioned=False):
        if type(decision) is not dict or decision.keys() != {"requestId", "response", "sha256", "acceptanceStatus"} or (
                not matches(ID, decision["requestId"])):
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_customer_response")
        reply = decision["response"]
        if (type(reply) is not dict or reply.keys() != {"purpose", "subjectId", "actorId", "outcome",
                                                       "packageSha256", "notes", "recordedAt"}
                or reply["purpose"] != "E21" or reply["subjectId"] != release["releaseId"]
                or reply["actorId"] != release["recipientId"] or reply["packageSha256"] != release["packageSha256"]
                or reply["outcome"] not in ("accepted", "accepted_with_comments", "rejected")
                or not utc(reply["recordedAt"]) or type(reply["notes"]) is not list or len(reply["notes"]) > 4
                or not all(isinstance(note, str) and 0 < len(note.strip()) and len(note) <= 512 for note in reply["notes"])
                or sha256(canonical(reply).encode()).hexdigest() != decision["sha256"]):
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_customer_response")
        state = "rejected" if reply["outcome"] == "rejected" else "accepted"
        RegisteredDispatch.check_e30(decision["acceptanceStatus"], release, state, decision["sha256"],
                                     decision["requestId"], reply["recordedAt"], versioned=versioned)

    @staticmethod
    def check_e30(value, release, state, pin, request_id, recorded_at, *, versioned=False):
        expected = {"purpose": "E30", "transferId": release["releaseId"] + "/" + release["releaseRevision"],
                    "requestId": request_id, "recipientId": release["recipientId"], "status": state,
                    "sourceSha256": pin, "releaseId": release["releaseId"], "baselineId": release["baselineId"],
                    "recordedAt": recorded_at}
        if versioned:
            expected["transferId"] += "/" + release["recipientId"]
        if value != expected:
            raise DispatchError(HTTPStatus.BAD_GATEWAY, "invalid_delivery_status")

    @staticmethod
    def valid_previous(previous, current, generation):
        if generation == 1:
            return previous is None
        return (type(previous) is dict and previous.keys() == current.keys()
                and previous["projectId"] == current["projectId"] and previous["kind"] == current["kind"]
                and matches(ID, previous["packageId"]) and matches(ID, previous["revision"])
                and matches(SHA, previous["manifestSha256"]))
