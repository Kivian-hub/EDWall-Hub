"""Read and recover a Hub baseline catalog from pinned rehearsal publications."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from threading import Lock

from portable.build import ROOT

KIT = ROOT / ".local/contracts/ct3-0.1.0"
from server.transfer import as_reference, load_contracts, verified_sources

_, packages, validation = load_contracts(verified_sources(KIT))
from edwall_contracts.delivery import RequiredDelivery, confirmed_recipients


class CatalogError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise CatalogError(code, message)


def key(ref):
    return ref["projectId"], ref["packageId"], ref["revision"]


def within(root, relative):
    path = root / relative
    require(path.resolve() == path and path.is_relative_to(root), "CATALOG_INVALID", "Expected an in-place package member")
    return path


class PublicationCatalog:
    def __init__(self, root, project, entries):
        self.root = root
        self.project = project
        self.entries = {}
        self.checked = {}
        for entry in entries:
            reference = entry["reference"]
            require(within(root, entry["manifest"]).parent != root, "CATALOG_INVALID",
                    "Keep publication members in a package subdirectory")
            require(reference["projectId"] == project, "PROJECT_MISMATCH", "Foreign publication in project inventory")
            identity = key(reference)
            previous = self.entries.get(identity)
            require(previous is None or previous == entry, "IDEMPOTENCY_CONFLICT",
                    "Different inventory entries share an immutable publication ID")
            self.entries[identity] = entry

    def resolve(self, reference):
        identity = key(reference)
        entry = self.entries.get(identity)
        require(entry is not None, "REVISION_UNAVAILABLE", f"Missing pinned revision {identity}")
        require(reference == entry["reference"], "DIGEST_MISMATCH", f"Pin differs for {identity}")
        if identity not in self.checked:
            manifest_path = within(self.root, entry["manifest"])
            try:
                raw = manifest_path.read_bytes()
                require(hashlib.sha256(raw).hexdigest() == reference["manifestSha256"],
                        "DIGEST_MISMATCH", f"Manifest bytes differ for {identity}")
                manifest = json.loads(raw)
                files = {row["path"]: within(manifest_path.parent, row["path"]).read_bytes()
                         for row in manifest["files"]}
            except FileNotFoundError as error:
                raise CatalogError("REVISION_UNAVAILABLE", f"Missing pinned file: {error.filename}") from error
            packet = packages.inspect_package(raw, files, project_id=self.project,
                                              purpose=manifest["purpose"], training=True)
            require(packet.synthetic, "ACCESS_DENIED", "Prototype accepts synthetic publications only")
            require(as_reference(packet) == reference, "DIGEST_MISMATCH", f"Package identity differs for {identity}")
            self.checked[identity] = packet, json.loads(files["data/payload.json"])
        return self.checked[identity][0]

    def closure(self, reference):
        return packages.verify_closure(
            self.resolve(reference),
            lambda pin: self.resolve({"projectId": pin.project_id, "packageId": pin.package_id,
                                      "revision": pin.revision, "kind": pin.kind,
                                      "manifestSha256": pin.manifest_sha256}),
            training=True,
        )

    def algorithms(self, reference):
        self.resolve(reference)
        return self.checked[key(reference)][1]["algorithms"]


def read_journal(path):
    lines = path.read_bytes().split(b"\n")
    tail = lines.pop()
    try:
        return [json.loads(line) for line in lines], bool(tail)
    except (UnicodeError, ValueError) as error:
        raise CatalogError("JOURNAL_CORRUPT", "Malformed complete journal record") from error


class Recovery:
    def __init__(self, publications, manifest):
        self.publications = publications
        self.required = manifest["requiredRecipients"]
        require(isinstance(self.required, list) and len(self.required) == 2
                and all(isinstance(id_, str) and id_ for id_ in self.required)
                and len(set(self.required)) == 2, "CATALOG_INVALID", "Expected two configured distinct recipients")
        self.slot = manifest["slot"]
        self.transfer_id = manifest["transferId"]
        self.active = manifest["checkpoint"]["active"]
        self.generation = manifest["checkpoint"]["generation"]
        require(type(self.generation) is int and self.generation >= 0, "CATALOG_INVALID", "Invalid checkpoint generation")
        self.active_closure = self.checked_baseline(self.active)
        self.candidate = None
        self.receipts = {}
        self.operations = {}
        self.applied_commits = []

    def checked_baseline(self, reference):
        require(reference["kind"] == "baseline", "CATALOG_INVALID", "Expected a baseline publication")
        return self.publications.closure(reference)

    def waiting(self):
        if self.candidate is None:
            return []
        reference = self.publications.resolve(self.candidate).reference
        required = [RequiredDelivery(recipient, self.transfer_id, reference) for recipient in self.required]
        _, waiting = confirmed_recipients(required, self.receipts.values())
        return list(waiting)

    def replay(self, event):
        action = event.get("event")
        require(action in ("stage", "receipt", "commit"), "JOURNAL_CORRUPT", "Unknown event")
        if action == "receipt":
            receipt = event["receipt"]
            event_id = ("receipt", receipt["recipientId"], receipt["operationId"])
        else:
            require(isinstance(event.get("id"), str) and event["id"], "JOURNAL_CORRUPT", "Missing event ID")
            event_id = (event["id"],)
        previous = self.operations.get(event_id)
        if previous is not None:
            require(previous == event, "IDEMPOTENCY_CONFLICT", "Journal identity was reused with different data")
            return
        if action == "stage":
            require(self.candidate is None, "STATE_CONFLICT", "A candidate is already pending")
            candidate = event["candidate"]
            self.checked_baseline(candidate)
            require(candidate != self.active, "STATE_CONFLICT", "Candidate already active")
            self.candidate = candidate
            self.receipts.clear()
        elif action == "receipt":
            require(self.candidate is not None and receipt["projectId"] == self.publications.project
                    and receipt["recipientId"] in self.required and receipt["slot"] == self.slot
                    and receipt["transferId"] == self.transfer_id,
                    "RECEIPT_SCOPE", "Receipt does not address the staged delivery")
            require(receipt["reference"] == self.candidate, "DIGEST_MISMATCH", "Receipt pins a different candidate")
            if receipt["status"] in ("applied", "restored"):
                require(receipt["current"] == self.candidate, "DIGEST_MISMATCH", "Receipt confirms different active bytes")
            self.receipts[event_id] = receipt
        else:
            require(self.candidate is not None and self.active == event["from"] and self.candidate == event["to"]
                    and type(event["generation"]) is int and event["generation"] == self.generation + 1,
                    "STALE_REVISION", "Commit does not follow the active generation and candidate")
            require(not self.waiting(), "CONFIRMATION_REQUIRED", "Mandatory confirmations are missing")
            self.active_closure = self.checked_baseline(self.candidate)
            self.active = self.candidate
            self.candidate = None
            self.generation = event["generation"]
            self.applied_commits.append(event)
        self.operations[event_id] = event

    def snapshot(self, notice, dropped_tail):
        review = []
        if notice and any(package.kind == "standard" and package.package_id == notice["packageId"]
                          and package.revision != notice["claimedRevision"] for package in self.active_closure):
            review.append(self.active)
        diff = []
        if self.candidate:
            active_algs = self.publications.algorithms(self.active)
            candidate_algs = self.publications.algorithms(self.candidate)
            active_set = set(active_algs)
            candidate_set = set(candidate_algs)
            diff = list(dict.fromkeys(
                [item for item in candidate_algs if item not in active_set]
                + [item for item in active_algs if item not in candidate_set]
            ))
        return {"state": "recovered", "synthetic": True, "projectId": self.publications.project,
                "active": self.active, "generation": self.generation, "candidate": self.candidate,
                "waiting": self.waiting(), "reviewRequired": review, "algorithmDiff": diff,
                "activeComposition": [as_reference(item) for item in self.active_closure],
                "publications": list(self.publications.entries.values()),
                "journal": list(self.operations.values()), "commits": self.applied_commits,
                "discardedUnterminatedTail": dropped_tail}


def write_snapshot(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                     suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(data, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def recover_snapshot(inventory, journal):
    manifest = json.loads(inventory.read_bytes())
    require(manifest["synthetic"] is True, "ACCESS_DENIED", "This workspace accepts synthetic publications only")
    publications = PublicationCatalog(inventory.parent, manifest["projectId"], manifest["packages"])
    events, dropped_tail = read_journal(journal)
    recovery = Recovery(publications, manifest)
    for event in events:
        recovery.replay(event)
    return recovery.snapshot(manifest.get("notice"), dropped_tail)


class BaselineStore:
    """A Hub Server view over operator-pinned, local rehearsal inputs."""

    def __init__(self, workspace):
        self.folder = workspace.resolve(strict=True)
        require(self.folder.is_dir() and self.folder.is_relative_to(ROOT / ".local"),
                "CATALOG_INVALID", "Use a workspace directory under Hub/.local")
        self.lock = Lock()

    def file(self, name):
        return within(self.folder, name)

    def read(self):
        try:
            snapshot = json.loads(self.file("catalog.json").read_bytes())
        except FileNotFoundError as error:
            raise CatalogError("CATALOG_UNAVAILABLE", "Recover the catalog from its pinned inventory and journal") from error
        require(snapshot["synthetic"] is True, "ACCESS_DENIED", "Expected an isolated rehearsal snapshot")
        return snapshot

    @staticmethod
    def summary(snapshot):
        return {name: snapshot[name] for name in (
            "synthetic", "projectId", "active", "generation", "candidate", "waiting",
            "reviewRequired", "algorithmDiff", "discardedUnterminatedTail",
        )} | {
            "revisions": [item["reference"] for item in snapshot["publications"]
                          if item["reference"]["kind"] == "baseline"]
        }

    def list(self):
        with self.lock:
            return self.summary(self.read())

    def detail(self, package_id, revision):
        with self.lock:
            snapshot = self.read()
            catalog = PublicationCatalog(self.folder, snapshot["projectId"], snapshot["publications"])
            entry = catalog.entries.get((snapshot["projectId"], package_id, revision))
            require(entry is not None and entry["reference"]["kind"] == "baseline",
                    "REVISION_UNAVAILABLE", "Requested baseline revision is unavailable")
            ref = entry["reference"]
            return {"reference": ref, "active": ref == snapshot["active"],
                    "algorithms": catalog.algorithms(ref),
                    "composition": [as_reference(item) for item in catalog.closure(ref)]}

    def rebuild(self, allowed):
        with self.lock:
            require(allowed(), "ACCESS_DENIED", "The coordinator role is required")
            snapshot = recover_snapshot(self.file("inventory.json"), self.file("journal.ndjson"))
            try:
                previous = self.read()
            except CatalogError as error:
                if error.code != "CATALOG_UNAVAILABLE":
                    raise
            except (ValueError, TypeError, KeyError) as error:
                raise CatalogError("CATALOG_INVALID", "Existing snapshot must be isolated before recovery") from error
            else:
                journal = previous["journal"]
                require(snapshot["projectId"] == previous["projectId"]
                        and snapshot["generation"] >= previous["generation"]
                        and snapshot["journal"][:len(journal)] == journal
                        and (snapshot["generation"] > previous["generation"] or snapshot["active"] == previous["active"]),
                        "STALE_REVISION", "Recovery inputs would replace published history")
                references = {key(item["reference"]): item["reference"] for item in snapshot["publications"]}
                require(all(references.get(key(item["reference"])) == item["reference"]
                            for item in previous["publications"]),
                        "IDEMPOTENCY_CONFLICT", "Recovery inputs would remove or replace a pinned publication")
            require(allowed(), "ACCESS_DENIED", "The coordinator role is required")
            write_snapshot(self.file("catalog.json"), snapshot)
            return self.summary(snapshot)

