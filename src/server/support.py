"""Translate local outcomes to fixed categories. Never collect the request or error text."""

import json

from server.registered_dispatch import ID, matches
from server.registered_routes import RegisteredRoutes


def registration_scope(dispatcher):
    if dispatcher is None:
        return None
    if isinstance(dispatcher, RegisteredRoutes):
        return sorted(dispatcher.partitions)
    return [dispatcher.project, dispatcher.scope, dispatcher.origin, dispatcher.policy_digest,
            sorted(dispatcher.recipients)]


ACTIONS = {
    ("POST", "/api/registry"): "registry",
    ("POST", "/api/handover/dispatch"): "send",
    ("POST", "/api/handover/retry"): "retry",
    ("POST", "/api/handover/activation-status"): "activation",
    ("POST", "/api/handover/observe-delivery"): "decisions",
    ("GET", "/api/handover/receipts"): "receipts",
    ("GET", "/api/handover/deliveries"): "deliveries",
    ("GET", "/api/handover/assignments"): "deliveries",
    ("GET", "/api/handover/view"): "load",
    ("POST", "/api/handover/view"): "preferences",
    ("GET", "/api/transfer"): "transfers",
    ("POST", "/api/transfer"): "transfer",
    ("POST", "/api/baselines"): "refresh",
    ("GET", "/api/baselines"): "catalog",
    ("GET", "/api/navigation"): "search",
    ("GET", "/api/navigation/source"): "source",
    ("GET", "/api/ew02"): "reviews",
    ("GET", "/api/ew04"): "history",
    ("GET", "/api/intake"): "inventory",
    ("POST", "/api/ew02"): "review",
    **{("POST", "/api/intake/E" + str(i)): "intake" for i in range(25, 29)},
    ("POST", "/api/intake/E29"): "assemble",
}


class Attempt:
    def __init__(self, method, path):
        self.action = ACTIONS.get((method, path))
        self.path = path
        self.key = None
        self.replays = 0

    def identify(self, body):
        if self.action == "registry":
            key = body.get("operation")
            if matches(ID, key):
                self.key = "registry:" + key
        elif self.action in ("send", "retry", "activation"):
            key = body.get("transferId")
            if matches(ID, key):
                self.key = "delivery:" + key
        elif self.action == "transfer":
            action = body.get("action")
            if action in ("stage", "preview", "activate", "cancel"):
                self.action = action
                self.link(body, "projectId", "recipientId", "slot", "transferId")
        elif self.action in ("intake", "assemble"):
            name = "packageId" if self.action == "intake" else "baselineId"
            self.link(body, "projectId", name, "revision")
        elif self.action == "review":
            self.link(body, "rowId", "receiptId")

    def link(self, body, *fields):
        # The store derives an account-scoped number. Never persist this transient key.
        values = [body.get(field) for field in fields]
        if all(isinstance(v, str) and 0 < len(v) <= 256 and v.strip() for v in values):
            self.key = json.dumps([self.path, *values], ensure_ascii=True)

    def replay(self):
        self.replays += 1

    def outcome(self, status, data):
        if not self.action or not isinstance(data, dict) or status == 401:
            return None
        if status == 403:
            return "receiver" if data.get("error") == "receiver_access_denied" else "access"
        if status == 409:
            return "changed" if data.get("error") in ("revision_conflict", "STALE_REVISION") else "conflict"
        if status >= 500:
            return "unavailable"
        if status >= 400:
            return "missing" if status == 404 else "invalid"
        if self.action == "registry":
            return "repeat" if self.replays else "saved"
        if self.key and self.action in ("stage", "activate", "cancel", "intake", "assemble", "review"):
            return {"stage": "prepared", "activate": "applied", "cancel": "cancelled",
                    "intake": "registered", "assemble": "assembled", "review": "verified"}[self.action]
        if self.action in ("send", "retry", "decisions"):
            # Bulk requests can succeed at HTTP level but fail at individual recipients.
            states = data.get("recipients", {}).values()
            for failed, reason in (("denied", "receiver"), ("conflict", "conflict"),
                                   ("unavailable", "unavailable")):
                if failed in states:
                    return reason
            if self.action in ("send", "retry"):
                return "repeat" if self.replays and self.replays == len(states) else "staged"
        return None
