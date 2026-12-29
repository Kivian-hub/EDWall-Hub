"""Verify recipient observations before appending to the Hub journal."""
from hashlib import sha256

from server.registered_dispatch import ID, SHA, matches, utc
from server.registered_receipts import canonical


def require(valid):
    if not valid:
        raise ValueError("invalid delivery history")


def documents(issue, prior):
    release = issue["release"]
    files = {item["path"]: item["sha256"] for item in release["files"]}
    objects = {row["objectId"]: row for row in release["items"]}
    require(len(files) == len(release["files"]) and len(objects) == len(release["items"]))
    pending = set(files) - {"e04.json", "e16.json", "e17.json"}
    require(pending and type(issue["documents"]) is list)
    old = {row["path"]: row for row in prior["documents"]}
    result = {}
    for doc in issue["documents"]:
        path = doc["path"]
        require(doc.keys() == {"path", "obligation", "dueAt", "objectId"} and path in pending
                and matches(SHA, files[path]) and utc(doc["dueAt"]) and isinstance(doc["obligation"], str)
                and 0 < len(doc["obligation"].strip()) <= 512)
        pending.remove(path)
        proof = [doc, files[path], objects[doc["objectId"]], release["scope"],
                 release["exceptions"], issue["inputs"], issue["policySha256"]]
        basis = sha256(canonical(proof).encode()).hexdigest()
        same = path in old and old[path]["basis"] == basis
        carry = same and old[path]["status"] == "approved" and not prior["withdrawn"]
        result[path] = dict(doc, basis=basis, sha256=files[path],
                            change="unchanged" if same else "changed" if path in old else "new",
                            status="approved" if carry else "pending",
                            sourcePackageSha256=old[path]["sourcePackageSha256"] if carry else None)
    require(not pending)
    return result, [path for path in old if path not in result]


def replay(client, row, prior):
    issue = row["issue"]
    release = issue["release"]
    pin = release["packageSha256"]
    items, removed = documents(issue, prior)
    flags = dict(viewed=False, withdrawn=False, received=False, dispatched=False)
    seen = set()
    decision = None
    require(type(row["events"]) is list)
    for event in row["events"]:
        request = event["requestId"]
        require(not flags["withdrawn"] and matches(ID, request) and request not in seen)
        seen.add(request)
        if "response" in event:
            client.check_customer_response(event, release, versioned=True)
            require(decision is None)
            decision = event
            reply = event["response"]
            states = {r["status"] for r in items.values()}
            if reply["outcome"] == "accepted":
                require(states == {"approved"})
            if reply["outcome"] == "accepted_with_comments":
                require(reply["notes"] and "returned" not in states)
            continue
        action, actor = event["event"], event["actorId"]
        keys = {"event", "actorId", "recordedAt", "packageSha256", "requestId"}
        require(event["packageSha256"] == pin and utc(event["recordedAt"]) and isinstance(actor, str)
                and 0 < len(actor.strip()) <= 80
                and ((action in ("dispatched", "withdrawn")) == (actor != release["recipientId"])))
        if action in ("approved", "returned"):
            keys.update(("document", "basis"))
            item = items[event["document"]]
            require(item["basis"] == event["basis"] and item["status"] == "pending" and decision is None)
            item.update(status=action, sourcePackageSha256=pin)
        else:
            require(action in flags and not flags[action])
            flags[action] = True
            if action in ("dispatched", "received"):
                keys.add("deliveryStatus")
                client.check_e30(event["deliveryStatus"], release, action, issue["archiveSha256"],
                                 request, event["recordedAt"], versioned=True)
        require(event.keys() == keys)
    expected = dict(issue=issue, decision=decision, documents=list(items.values()), removed=removed,
                    events=row["events"], **flags)
    require(canonical(row) == canonical(expected))


def verified_history(client, view, name):
    require(view["schema"] == "handover-local-delivery/2" and type(view["history"]) is list)
    history = view["history"]
    empty = dict(issue=None, decision=None, documents=[], removed=[], events=[], withdrawn=False,
                 viewed=False, dispatched=False, received=False)
    prior = empty
    revisions = set()
    for row in history:
        issue = row["issue"]
        client.check_issue(issue, versioned=True)
        release = issue["release"]
        require(release["recipientId"] == name and issue["issuerId"] != name
                and release["releaseRevision"] not in revisions)
        revisions.add(release["releaseRevision"])
        if prior["issue"]:
            old = prior["issue"]["release"]
            require(release["releaseId"] == old["releaseId"] and issue["previousPackageSha256"] == old["packageSha256"])
        else:
            require(issue["previousPackageSha256"] is None)
        replay(client, row, prior)
        prior = row
    current = {k: v for k, v in view.items() if k not in ("schema", "history")}
    require(canonical(current) == canonical(empty if current["issue"] is None else prior))
    return history
