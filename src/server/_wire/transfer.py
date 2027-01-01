# EDWall contributors, Apache-2.0. Adapted for in-package exchange.

"""Versioned transfer operations, stored atomically by the recipient."""
import json
import sqlite3
from contextlib import closing

from .validation import require, utc

from .projection import ID, _match, _reference

VERSION = "0.1.0"
ACTIONS = ("stage", "preview", "activate", "status", "cancel", "resume", "rollback", "resolve", "evaluate", "decide")
READ_ONLY_ACTIONS = frozenset(("resolve", "status", "resume", "evaluate", "preview"))
MAX_GENERATION = 2**53 - 1
COMMON = {"action", "projectId", "recipientId", "slot"}
FIELDS = {
    "stage": {"transferId", "reference"},
    "preview": {"transferId"},
    "activate": {"transferId", "requestId", "idempotencyKey", "expectedGeneration"},
    "status": {"transferId"},
    "cancel": {"transferId", "requestId", "idempotencyKey"},
    "resume": {"transferId"},
    "rollback": {"transferId", "requestId", "idempotencyKey", "expectedGeneration", "sourceTransferId"},
    "resolve": set(),
    "evaluate": {"transferId"},
    "decide": {"transferId", "requestId", "idempotencyKey", "decision"},
}


def empty_state():
    return {"slots": {}, "revisions": {}, "transfers": {}, "requests": {}}


class SQLiteTransferStore:
    """One transaction covers generation, history and the replayable receipt."""
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute("PRAGMA busy_timeout=5000")
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS contracts_transfer_01 ("
                "project TEXT, recipient TEXT, state TEXT NOT NULL, PRIMARY KEY(project, recipient))")

    def transact(self, project, recipient, reduce, *, read_only=False):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("PRAGMA busy_timeout=5000")
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("BEGIN" if read_only else "BEGIN IMMEDIATE")
            row = connection.execute("SELECT state FROM contracts_transfer_01 WHERE project=? AND recipient=?",
                                     (project, recipient)).fetchone()
            state = json.loads(row[0]) if row else empty_state()
            result, changed = reduce(state)
            if changed:
                if read_only:
                    raise ValueError("read_only transaction cannot persist changes")
                connection.execute("""
                    INSERT INTO contracts_transfer_01(project, recipient, state) VALUES (?, ?, ?)
                    ON CONFLICT(project, recipient) DO UPDATE SET state=excluded.state
                    """, (project, recipient, json.dumps(state, ensure_ascii=False, separators=(",", ":"))))
        return result


def _result(operation, slot=None):
    status = {"status": operation["status"], "receipt": operation.get("receipt"),
              "decisionReceipt": operation.get("decisionReceipt")}
    if slot is not None:
        status["generation"] = slot["generation"]
        status["active"] = slot["active"]
        status["candidate"] = operation["reference"]
    return status


def _receipt(request, actor, clock, operation, status, slot, previous):
    time = clock()
    utc(time, "receipt.recordedAt")
    return dict(protocolVersion=VERSION, projectId=request["projectId"], recipientId=request["recipientId"],
                slot=request["slot"], transferId=request["transferId"], operationId=request["idempotencyKey"], requestId=request["requestId"],
                reference=operation["reference"], status=status, generation=slot["generation"],
                previous=previous, current=slot["active"], actorId=actor, recordedAt=time)


def _identity(reference):
    return reference["packageId"] + "/" + reference["revision"]


def _request(request, actor):
    require(isinstance(request, dict), "operation")
    action = request.get("action")
    require(isinstance(action, str) and action in FIELDS, "operation.action", "supported operation", "UNSUPPORTED_OPERATION")
    require(request.keys() == COMMON | FIELDS[action], "operation", "required fields")
    for field in request.keys() - {"action", "reference", "expectedGeneration", "decision"}:
        require(_match(request[field], ID), "operation." + field, "identifier")
    require(_match(actor, ID), "operation.actorId", "trusted actor")
    if "expectedGeneration" in request:
        generation = request["expectedGeneration"]
        require(type(generation) is int and 0 <= generation <= MAX_GENERATION, "operation.expectedGeneration")
    if "reference" in request:
        _reference(request["reference"], "operation.reference")
        require(request["reference"]["projectId"] == request["projectId"], "operation.reference",
                "same project", "PROJECT_MISMATCH")
    if "decision" in request:
        require(request["decision"] in ("accepted", "rejected", "changes-requested"), "operation.decision")
    return action


def execute(store, request, *, actor, authorize, verify, clock, compare=None, expected_reference=None,
            receipt_only=False):
    """Run one command with fresh recipient permissions.

    authorize(request, actor, reference) and verify(request, actor, reference)
    are synchronous callbacks supplied by the recipient. verify must check the
    registered profile, exact bytes and pins, domain completeness and parents
    using the current immutable store. An unavailable verifier or a false
    result aborts the operation. compare(previous, candidate) can add the
    recipient's domain diff. No callback should mutate the active catalog.
    """
    action = _request(request, actor)

    def reduce(state):
        slot = state["slots"].get(request["slot"], {"generation": 0, "active": None})
        transfer_id = request.get("transferId")
        operation = state["transfers"].get(transfer_id)
        reference = request.get("reference")
        if action == "resolve":
            reference = slot["active"]
        elif operation is not None and operation["slot"] == request["slot"] and action != "stage":
            reference = operation["reference"]
        elif action == "rollback":
            source = state["transfers"].get(request["sourceTransferId"])
            if source is not None and source["slot"] == request["slot"]:
                reference = source["reference"]
        def visible(candidate):
            require(authorize(request, actor, candidate) is True, "operation", "current permission", "ACCESS_DENIED")

        def visible_receipt(receipt):
            if receipt:
                for field in ("reference", "previous", "current"):
                    if receipt[field] is not None:
                        visible(receipt[field])

        visible(reference)
        if expected_reference is not None:
            require(reference == expected_reference, "operation.reference", "sender-pinned revision",
                    "REVISION_UNAVAILABLE")

        key = request.get("idempotencyKey")
        bound_request = {field: value for field, value in request.items() if field != "requestId"}
        if key is not None and key in state["requests"]:
            saved = state["requests"][key]
            require(saved["actor"] == actor and saved["request"] == bound_request,
                    "operation.idempotencyKey", "identical request", "IDEMPOTENCY_CONFLICT")
            visible_receipt(saved["receipt"])
            if receipt_only:
                operation_receipt = "decisionReceipt" if action == "decide" else "receipt"
                require(operation is not None and operation.get(operation_receipt) == saved["receipt"],
                        "operation.receipt", "matching transfer and request history", "DIGEST_MISMATCH")
            return saved["receipt"], False
        require(not receipt_only, "operation.receipt", "recorded request", "REVISION_UNAVAILABLE")
        if action == "resolve":
            return slot, False
        if operation is not None:
            require(operation["slot"] == request["slot"], "operation.transferId", "same target", "IDEMPOTENCY_CONFLICT")

        def remember(value):
            state["requests"][key] = {"actor": actor, "request": bound_request, "receipt": value}
            return value, True

        def check_candidate(candidate):
            require(verify(request, actor, candidate) is True, "operation.reference",
                    "available verified revision and parents", "REVISION_UNAVAILABLE")
            bound = state["revisions"].get(_identity(candidate))
            require(bound is None or bound == candidate, "operation.reference", "identical revision",
                    "IDEMPOTENCY_CONFLICT")

        if action == "stage":
            if operation is not None:
                require(operation["reference"] == reference, "operation.transferId", "same transfer bytes",
                        "IDEMPOTENCY_CONFLICT")
                visible_receipt(operation.get("receipt"))
                visible_receipt(operation.get("decisionReceipt"))
                return _result(operation), False
            check_candidate(reference)
            operation = {"slot": request["slot"], "reference": reference, "status": "staged"}
            state["transfers"][transfer_id] = operation
            return _result(operation), True
        if action == "rollback":
            require(operation is None, "operation.transferId", "new rollback transfer", "IDEMPOTENCY_CONFLICT")
            source = state["transfers"].get(request["sourceTransferId"])
            require(source is not None and source["slot"] == request["slot"] and source["status"] in ("applied", "restored"),
                    "operation.sourceTransferId", "previously applied revision", "REVISION_UNAVAILABLE")
            operation = {"slot": request["slot"], "reference": source["reference"], "status": "staged"}
        require(operation is not None, "operation.transferId", "known transfer", "REVISION_UNAVAILABLE")
        if action in ("status", "resume"):
            visible_receipt(operation.get("receipt"))
            visible_receipt(operation.get("decisionReceipt"))
            return _result(operation), False
        if action in ("evaluate", "preview"):
            require(operation["status"] == "staged", "operation.status", "staged transfer", "STATE_CONFLICT")
            check_candidate(operation["reference"])
            if slot["active"] is not None:
                visible(slot["active"])
            view = _result(operation, slot)
            if compare is not None:
                view["changes"] = compare(slot["active"], operation["reference"])
            return view, False
        previous = slot["active"]
        if previous is not None:
            visible(previous)
        if action == "decide":
            require(operation["status"] in ("applied", "restored") and "decisionReceipt" not in operation,
                    "operation.status", "applied transfer without a decision", "STATE_CONFLICT")
            # A historical objection is evidence. Positive acceptance requires
            # the currently active bytes and all of their parents to still exist.
            if request["decision"] == "accepted":
                require(previous == operation["reference"], "operation.reference",
                        "active revision", "STALE_REVISION")
                check_candidate(operation["reference"])
            receipt = _receipt(request, actor, clock, operation, "decided", slot, previous)
            receipt["decision"] = request["decision"]
            operation["decisionReceipt"] = receipt
            return remember(receipt)
        require(operation["status"] == "staged", "operation.status", "staged transfer", "STATE_CONFLICT")
        if action == "cancel":
            operation["status"] = "cancelled"
        else:
            require(slot["generation"] == request["expectedGeneration"], "operation.expectedGeneration",
                    "current generation", "STALE_REVISION")
            require(slot["generation"] < MAX_GENERATION, "operation.generation", "available generation", "INPUT_LIMIT")
            check_candidate(operation["reference"])
            state["revisions"][_identity(operation["reference"])] = operation["reference"]
            slot = {"generation": slot["generation"] + 1, "active": operation["reference"]}
            state["slots"][request["slot"]] = slot
            operation["status"] = "restored" if action == "rollback" else "applied"
        receipt = _receipt(request, actor, clock, operation, operation["status"], slot, previous)
        operation["receipt"] = receipt
        state["transfers"][transfer_id] = operation
        return remember(receipt)

    return store.transact(request["projectId"], request["recipientId"], reduce,
                          read_only=receipt_only or action in READ_ONLY_ACTIONS)
