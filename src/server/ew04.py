"""EW-04 Hub exchange status: dispatch, receipt and recipient decision shown separately."""
from __future__ import annotations

import json
import re
from pathlib import Path


SCHEMA_VERSION = "ew04-hub-exchange-status-1"
SCOPES = frozenset({"training-structural"})
TRANSFER_FIELDS = frozenset({"transferId", "projectId", "route", "packageId", "revision"})
DISPATCH_FIELDS = frozenset({"from", "to", "at", "request", "requestStatus",
                             "manifestSha256", "payloadSha256"})
RECEIPT_FIELDS = frozenset({"id", "sha256", "at", "evidence", "verifierExit",
                            "verifierChecks", "closurePassed"})
DECISION_FIELDS = frozenset({"value", "recipient", "productAcceptance",
                             "publication", "profileState"})
RETURN_COMMON = frozenset({"kind", "preparedAt", "manifestSha256", "payloadSha256",
                           "manifest", "payload", "status", "reason", "responsibleId",
                           "dueAt", "evidence"})
RETURN_DATA_FIELDS = RETURN_COMMON | {"subject"}
RETURN_MODEL_FIELDS = RETURN_COMMON | {"snapshotId", "modelRevision", "elementId",
                                        "savedViewId", "requirement"}
RETURN_STATUSES = frozenset({"open", "reopened", "resolved", "withdrawn"})
REFERENCE_FIELDS = frozenset({"packageId", "revision", "manifestSha256", "payloadSha256", "evidence"})
RELEASE_FIELDS = frozenset({"baseline", "set", "compositionSha256", "decisionId", "decisionSha256"})
RESPONSE_FIELDS = frozenset({"packageId", "revision", "manifestSha256", "payloadSha256", "outcome",
                             "actorId", "recordedAt", "recordSha256", "evidence"})
HEX = frozenset("0123456789abcdef")
UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def _text(value, limit=240):
    return isinstance(value, str) and 0 < len(value) <= limit and value.strip() == value


def _sha(value):
    return isinstance(value, str) and len(value) == 64 and all(c in HEX for c in value)


def _utc(value):
    return isinstance(value, str) and UTC.fullmatch(value) is not None


def _valid_subject(subject):
    if type(subject) is not dict or not _text(subject.get("kind")):
        return False
    if subject["kind"] == "attribute":
        return set(subject) == {"kind", "objectId", "propertyId"} and all(
            _text(subject[key]) for key in ("objectId", "propertyId"))
    if subject["kind"] == "relation":
        return set(subject) == {"kind", "objectId", "relationId", "targetId"} and all(
            _text(subject[key]) for key in ("objectId", "relationId", "targetId"))
    return False


def _validate_return(block):
    if type(block) is not dict or block.get("kind") not in ("return-data", "return-model"):
        raise ValueError("EW-04 return request is invalid")
    fields = RETURN_DATA_FIELDS if block["kind"] == "return-data" else RETURN_MODEL_FIELDS
    if set(block) != fields:
        raise ValueError("EW-04 return request fields are invalid")
    for key in ("manifest", "payload", "reason", "responsibleId"):
        if not _text(block[key]):
            raise ValueError("EW-04 return request field is invalid")
    if not _sha(block["manifestSha256"]) or not _sha(block["payloadSha256"]):
        raise ValueError("EW-04 return request digest is invalid")
    if not _utc(block["preparedAt"]) or not _utc(block["dueAt"]):
        raise ValueError("EW-04 return request time is invalid")
    if block["status"] not in RETURN_STATUSES:
        raise ValueError("EW-04 return request status is invalid")
    evidence = block["evidence"]
    if not isinstance(evidence, list) or not evidence or not all(_text(item) for item in evidence):
        raise ValueError("EW-04 return request evidence is invalid")
    if block["kind"] == "return-data":
        if not _valid_subject(block["subject"]):
            raise ValueError("EW-04 return-data subject is invalid")
    else:
        for key in ("snapshotId", "modelRevision", "elementId", "savedViewId", "requirement"):
            if not _text(block[key]):
                raise ValueError("EW-04 return-model field is invalid")




def _validate_reference(block, name):
    _require_fields(block, REFERENCE_FIELDS, "release " + name)
    for key in ("packageId", "revision", "evidence"):
        if not _text(block[key]):
            raise ValueError("EW-04 release reference field is invalid")
    if not _sha(block["manifestSha256"]) or not _sha(block["payloadSha256"]):
        raise ValueError("EW-04 release reference digest is invalid")


def _validate_release(block):
    _require_fields(block, RELEASE_FIELDS, "release")
    _validate_reference(block["baseline"], "baseline")
    _validate_reference(block["set"], "set")
    if not _sha(block["compositionSha256"]) or not _sha(block["decisionSha256"]):
        raise ValueError("EW-04 release digest is invalid")
    if not _text(block["decisionId"]):
        raise ValueError("EW-04 release decision id is invalid")


def _validate_response(block):
    _require_fields(block, RESPONSE_FIELDS, "response")
    for key in ("packageId", "revision", "outcome", "actorId", "evidence"):
        if not _text(block[key]):
            raise ValueError("EW-04 response field is invalid")
    if not _sha(block["manifestSha256"]) or not _sha(block["payloadSha256"]) or not _sha(block["recordSha256"]):
        raise ValueError("EW-04 response digest is invalid")
    if not _utc(block["recordedAt"]):
        raise ValueError("EW-04 response time is invalid")
    if not re.fullmatch(r"[a-z]+-training(?:-structural)?", block["outcome"]):
        raise ValueError("EW-04 response outcome must stay training-only")


def _require_fields(block, allowed, name):
    if type(block) is not dict or set(block) != allowed:
        raise ValueError(f"EW-04 {name} block is invalid")


def validate_ledger(data):
    """Return normalized exchange-status data or raise ValueError."""
    if type(data) is not dict or data.get("schemaVersion") != SCHEMA_VERSION:
        raise ValueError("Unsupported EW-04 exchange-status ledger")
    if data.get("scope") not in SCOPES or data.get("training") is not True:
        raise ValueError("EW-04 exchange-status ledger must be training-structural only")
    transfers = data.get("transfers")
    if not isinstance(transfers, list) or not transfers:
        raise ValueError("EW-04 exchange-status ledger has no transfers")
    seen = set()
    for transfer in transfers:
        if type(transfer) is not dict:
            raise ValueError("EW-04 transfer is invalid")
        if not TRANSFER_FIELDS <= set(transfer):
            raise ValueError("EW-04 transfer is incomplete")
        if set(transfer) & {"state", "status", "workflow", "outcome"}:
            raise ValueError("EW-04 transfer must not merge dispatch, receipt and decision into one state")
        for key in ("transferId", "projectId", "route", "packageId", "revision"):
            if not _text(transfer.get(key)):
                raise ValueError("EW-04 transfer field is invalid")
        if transfer["transferId"] in seen:
            raise ValueError("Duplicate EW-04 transfer id")
        seen.add(transfer["transferId"])
        for block_name in ("dispatch", "receipt", "decision"):
            if block_name not in transfer:
                raise ValueError("EW-04 transfer must expose dispatch, receipt and decision separately")
        dispatch, receipt, decision = (transfer[k] for k in ("dispatch", "receipt", "decision"))
        if dispatch is not None:
            _require_fields(dispatch, DISPATCH_FIELDS, "dispatch")
            for key in ("from", "to", "at", "request", "requestStatus"):
                if not _text(dispatch[key]):
                    raise ValueError("EW-04 dispatch field is invalid")
            if not _utc(dispatch["at"]):
                raise ValueError("EW-04 dispatch time is invalid")
            if not _sha(dispatch["manifestSha256"]) or not _sha(dispatch["payloadSha256"]):
                raise ValueError("EW-04 dispatch digest is invalid")
        if receipt is not None:
            _require_fields(receipt, RECEIPT_FIELDS, "receipt")
            for key in ("id", "at", "evidence"):
                if not _text(receipt[key]):
                    raise ValueError("EW-04 receipt field is invalid")
            if not _utc(receipt["at"]):
                raise ValueError("EW-04 receipt time is invalid")
            if not _sha(receipt["sha256"]):
                raise ValueError("EW-04 receipt digest is invalid")
            if (type(receipt["verifierExit"]) is not int or type(receipt["verifierChecks"]) is not int
                    or type(receipt["closurePassed"]) is not bool):
                raise ValueError("EW-04 receipt check fields are invalid")
        if decision is not None:
            _require_fields(decision, DECISION_FIELDS, "decision")
            for key in ("value", "recipient", "profileState"):
                if not _text(decision[key]):
                    raise ValueError("EW-04 decision field is invalid")
            if type(decision["productAcceptance"]) is not bool or type(decision["publication"]) is not bool:
                raise ValueError("EW-04 decision boundary must be boolean")
            if decision["productAcceptance"] is not False or decision["publication"] is not False:
                raise ValueError("EW-04 training decision cannot claim product acceptance or publication")
        if dispatch is not None and decision is not None and decision["recipient"] != dispatch["to"]:
            raise ValueError("EW-04 decision recipient does not match dispatch destination")
        if "returnRequest" in transfer and transfer["returnRequest"] is not None:
            _validate_return(transfer["returnRequest"])
        if transfer.get("release") is not None:
            _validate_release(transfer["release"])
        if transfer.get("response") is not None:
            _validate_response(transfer["response"])
    return data


class Ew04Routes:
    """Serve the EW-04 exchange-status ledger. It is read-only and has no worked state."""

    def __init__(self, ledger_path: Path):
        self.path = Path(ledger_path)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ValueError("EW-04 exchange-status ledger is unavailable") from error
        self._data = validate_ledger(data)

    def catalog(self):
        rows = self._data["transfers"]
        return {
            "schemaVersion": self._data["schemaVersion"],
            "scope": self._data["scope"],
            "training": True,
            "generatedAt": self._data.get("generatedAt"),
            "summary": {
                "transfers": len(rows),
                "dispatch": sum(row["dispatch"] is not None for row in rows),
                "receipt": sum(row["receipt"] is not None for row in rows),
                "decision": sum(row["decision"] is not None for row in rows),
                "returns": sum(row.get("returnRequest") is not None for row in rows),
                "releases": sum(row.get("release") is not None for row in rows),
                "responses": sum(row.get("response") is not None for row in rows),
            },
            "transfers": rows,
        }