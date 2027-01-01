"""Minimal Hub recipient check for the E26 data-inventory training wire package."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from server.transfer import training_contracts

_, packages, validation = training_contracts()
from edwall_contracts.profiles import resolve_profile

inspect_package = packages.inspect_package
verify_closure = packages.verify_closure
ContractError = validation.ContractError


class InventoryError(ValueError):
    """A recipient-level problem not covered by envelope inspection."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


REF_FIELDS = frozenset({"projectId", "packageId", "revision", "kind", "manifestSha256"})
PROFILE_FIELDS = frozenset({"kind", "producer", "profileVersion", "purpose"})
VALUE_FIELDS = frozenset({"kind", "objectId", "propertyId", "decisionId", "packageId",
                          "revision", "manifestSha256"})
LINK_FIELDS = frozenset({"kind", "objectId", "relationId", "targetId", "decisionId",
                         "packageId", "revision", "manifestSha256"})
INVENTORY_FIELDS = frozenset({"sourceRevisions", "rules", "profiles", "resultHashes",
                              "limitations", "agreedFacts"})


def _require(ok, code: str, message: str) -> None:
    if not ok:
        raise InventoryError(code, message)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _within(root: Path, relative: str) -> Path:
    _require(isinstance(relative, str) and bool(relative) and not Path(relative).is_absolute(),
             "FILE_PATH", f"unsafe relative path: {relative!r}")
    base = root.resolve()
    candidate = base / relative
    resolved = candidate.resolve()
    _require(resolved == candidate and resolved.is_relative_to(base),
             "FILE_PATH", f"path escapes root: {relative!r}")
    return resolved


def read_wire(directory: Path, *, training: bool = True, purpose: str | None = None) -> dict:
    """Read a wire directory and let Contracts validate the envelope and bytes."""
    directory = Path(directory)
    raw = _within(directory, "manifest.json").read_bytes()
    manifest = json.loads(raw)
    files_root = directory / "files"
    files = {row["path"]: _within(files_root, row["path"]).read_bytes()
             for row in manifest["files"]}
    present = {path.relative_to(files_root).as_posix()
               for path in files_root.rglob("*") if path.is_file()}
    _require(present == set(files), "FILE_INVENTORY", f"{directory}: files differ from manifest")
    selected = manifest["purpose"] if purpose is None else purpose
    packet = inspect_package(raw, files, project_id=manifest["projectId"], purpose=selected,
                             training=training)
    payload = json.loads(files["data/payload.json"])
    return {"directory": directory, "raw": raw, "manifest": manifest, "files": files,
            "payload": payload, "packet": packet,
            "manifestSha256": _sha(raw), "payloadSha256": _sha(files["data/payload.json"])}


def _resolve_reference(ref, field: str, index: int, project: str, by_identity: dict):
    _require(type(ref) is dict and set(ref) == REF_FIELDS, "REFERENCE_SHAPE", f"{field}[{index}]")
    _require(ref["projectId"] == project, "REFERENCE_PROJECT", f"{field}[{index}]")
    target = by_identity.get((ref["projectId"], ref["packageId"], ref["revision"]))
    _require(target is not None, "REFERENCE_UNAVAILABLE", f"{field}[{index}]")
    packet = target["packet"]
    _require(packet.kind == ref["kind"] and packet.manifest_sha256 == ref["manifestSha256"],
             "REFERENCE_MISMATCH", f"{field}[{index}]")
    return target


def validate_inventory_details(manifest: dict, payload: dict, dependencies: list[dict],
                               *, closure_identities: set | None = None) -> dict:
    """Validate the reference depth and agreed-fact lookups left to the recipient."""
    _require(type(payload) is dict and set(payload) == INVENTORY_FIELDS, "INVENTORY_FIELDS", "exact required fields")
    by_identity = {(d["manifest"]["projectId"], d["manifest"]["packageId"], d["manifest"]["revision"]): d
                   for d in dependencies}
    _require(len(by_identity) == len(dependencies), "DUPLICATE_PACKAGE", "dependency identities")
    counts = {field: len(payload[field]) for field in ("sourceRevisions", "rules", "profiles",
                                                       "resultHashes", "limitations", "agreedFacts")}
    for field in ("sourceRevisions", "rules", "resultHashes"):
        _require(type(payload[field]) is list, "PAYLOAD_FIELD", field)
        seen = set()
        for index, ref in enumerate(payload[field]):
            _resolve_reference(ref, field, index, manifest["projectId"], by_identity)
            identity = (ref["projectId"], ref["packageId"], ref["revision"])
            _require(identity not in seen, "DUPLICATE_REFERENCE", f"{field}[{index}]")
            seen.add(identity)

    _require(type(payload["profiles"]) is list, "PAYLOAD_FIELD", "profiles")
    profiles = []
    seen_profiles = set()
    for index, row in enumerate(payload["profiles"]):
        _require(type(row) is dict and set(row) == PROFILE_FIELDS, "PROFILE_SHAPE", f"profiles[{index}]")
        key = (row["kind"], row["producer"], row["profileVersion"], row["purpose"])
        _require(key not in seen_profiles, "DUPLICATE_PROFILE", f"profiles[{index}]")
        seen_profiles.add(key)
        profile = resolve_profile(*key)
        _require(profile is not None, "PROFILE_UNKNOWN", f"profiles[{index}]")
        profiles.append({"kind": profile.kind, "producer": profile.producer,
                         "profileVersion": profile.profile_version, "purpose": profile.purpose,
                         "recipient": profile.recipient, "state": profile.state})

    _require(type(payload["limitations"]) is list
             and all(type(item) is str and item for item in payload["limitations"]),
             "LIMITATIONS", "non-empty text list")

    fact_values = set()
    fact_links = set()
    for index, fact in enumerate(payload["agreedFacts"]):
        _require(type(fact) is dict, "AGREED_FACT_SHAPE", f"agreedFacts[{index}]")
        if fact.get("kind") == "value":
            _require(set(fact) == VALUE_FIELDS, "AGREED_FACT_SHAPE", f"agreedFacts[{index}]")
            fact_identity = (manifest["projectId"], fact["packageId"], fact["revision"])
            target = by_identity.get(fact_identity)
            _require(target is not None and (closure_identities is None or fact_identity in closure_identities),
                     "AGREED_FACT_UNAVAILABLE", f"agreedFacts[{index}]")
            _require(target["manifestSha256"] == fact["manifestSha256"], "AGREED_FACT_MISMATCH",
                     f"agreedFacts[{index}]")
            matches = [value for value in target["payload"].get("values", [])
                       if value.get("status") == "agreed"
                       and value.get("objectId") == fact["objectId"]
                       and value.get("propertyId") == fact["propertyId"]
                       and value.get("decisionId") == fact["decisionId"]]
            _require(len(matches) == 1, "AGREED_FACT_NOT_FOUND", f"agreedFacts[{index}]")
            fact_key = (fact["objectId"], fact["propertyId"], fact["decisionId"])
            _require(fact_key not in fact_values, "DUPLICATE_AGREED_FACT", f"agreedFacts[{index}]")
            fact_values.add(fact_key)
        elif fact.get("kind") == "link":
            _require(set(fact) == LINK_FIELDS, "AGREED_FACT_SHAPE", f"agreedFacts[{index}]")
            fact_identity = (manifest["projectId"], fact["packageId"], fact["revision"])
            target = by_identity.get(fact_identity)
            _require(target is not None and (closure_identities is None or fact_identity in closure_identities),
                     "AGREED_FACT_UNAVAILABLE", f"agreedFacts[{index}]")
            _require(target["manifestSha256"] == fact["manifestSha256"], "AGREED_FACT_MISMATCH",
                     f"agreedFacts[{index}]")
            matches = [link for link in target["payload"].get("links", [])
                       if link.get("status") == "agreed"
                       and link.get("objectId") == fact["objectId"]
                       and link.get("relationId") == fact["relationId"]
                       and link.get("targetId") == fact["targetId"]
                       and link.get("decisionId") == fact["decisionId"]]
            _require(len(matches) == 1, "AGREED_FACT_NOT_FOUND", f"agreedFacts[{index}]")
            fact_key = (fact["objectId"], fact["relationId"], fact["targetId"], fact["decisionId"])
            _require(fact_key not in fact_links, "DUPLICATE_AGREED_FACT", f"agreedFacts[{index}]")
            fact_links.add(fact_key)
        else:
            _require(False, "AGREED_FACT_KIND", f"agreedFacts[{index}]")

    return {"counts": counts, "profiles": profiles,
            "agreedFacts": {"values": len(fact_values), "links": len(fact_links)}}


def verify_e26_inventory(inventory_dir: Path, dependency_dirs: list[Path]) -> dict:
    """Return Hub recipient evidence for an acceptable E26 training inventory."""
    root = read_wire(inventory_dir, purpose="E26")
    manifest = root["manifest"]
    _require(manifest["kind"] == "data-inventory", "WRONG_PROFILE", "expected E26 data-inventory")
    profile = resolve_profile(manifest["kind"], manifest["producer"], manifest["profileVersion"],
                              manifest["purpose"])
    _require(profile is not None and profile.recipient == "Hub", "WRONG_RECIPIENT", "E26 recipient is Hub")
    dependencies = [read_wire(directory) for directory in dependency_dirs]
    by_identity = {d["packet"].identity: d["packet"] for d in dependencies}
    _require(len(by_identity) == len(dependencies), "DUPLICATE_PACKAGE", "dependency identities")
    chain = verify_closure(root["packet"], lambda pin: by_identity.get(pin.identity), training=True)
    chain_identities = {p.identity for p in chain}
    details = validate_inventory_details(manifest, root["payload"], dependencies,
                                         closure_identities=chain_identities)
    return {"manifestSha256": root["manifestSha256"], "payloadSha256": root["payloadSha256"],
            "profile": {"kind": profile.kind, "producer": profile.producer,
                        "profileVersion": profile.profile_version, "purpose": profile.purpose,
                        "recipient": profile.recipient, "state": profile.state},
            "counts": details["counts"], "profiles": details["profiles"],
            "agreedFacts": details["agreedFacts"],
            "closure": [{"packageId": p.package_id, "revision": p.revision, "kind": p.kind,
                         "manifestSha256": p.manifest_sha256} for p in chain]}


def receive_e26(store, directory, dependencies, *, project, scope, manifest_sha256, visible):
    """Import complete training bytes on a locally pinned, independently permitted route.

    Legacy structural reads do not grant import rights. The caller owns the catalog and
    serializes its policy updates with intake. No state changes until every check passes.
    """
    _require(callable(visible), "ACCESS_DENIED", "local policy required")
    root = read_wire(directory, purpose="E26")
    meta, payload = root["manifest"], root["payload"]
    _require(root["manifestSha256"] == manifest_sha256, "DIGEST_MISMATCH", "inventory pin")
    _require(meta["projectId"] == project, "PROJECT_MISMATCH", "inventory project")
    _require(scope and meta["scope"] == scope, "ACCESS_DENIED", "inventory scope")
    _require(meta["completeness"] == "complete" and set(root["files"]) == {"data/payload.json"}
             and meta["profileVersion"] == "0.1.0" and meta["producer"] == "edwall-audit"
             and meta["kind"] == "data-inventory", "INVALID_PACKAGE", "complete E26 only")
    _require(payload.keys() == INVENTORY_FIELDS and all(isinstance(v, list) for v in payload.values())
             and all(payload[k] for k in ("sourceRevisions", "profiles", "rules", "resultHashes")),
             "INVALID_PACKAGE", "inventory sections")
    sections = dict(payload, inputs=meta["inputs"], manifestLimitations=meta["limitations"])
    for key, rows in sections.items():
        for row in rows:
            _require(visible(key, row) is True, "ACCESS_DENIED", "outside assignment")
    sources = [read_wire(path) for path in dependencies]
    packets = {s["packet"].identity: s["packet"] for s in sources}
    _require(len(packets) == len(sources), "DUPLICATE_PACKAGE", "conflicting revision")
    chain = verify_closure(root["packet"], lambda item: packets.get(item.identity), training=True)
    validate_inventory_details(meta, payload, sources, closure_identities={p.identity for p in chain})
    by_hash = {s["manifestSha256"]: s["manifest"] for s in sources}
    _require(all(r["kind"] == "standard" for r in payload["rules"]), "INVALID_PACKAGE", "rule type")
    results = [by_hash[r["manifestSha256"]] for r in payload["resultHashes"]]
    expected = sorted(tuple(m[k] for k in sorted(PROFILE_FIELDS)) for m in results)
    declared = sorted(tuple(m[k] for k in sorted(PROFILE_FIELDS)) for m in payload["profiles"])
    _require(sorted(set(expected)) == declared, "REVISION_UNAVAILABLE", "result profile")
    agreed = {r["manifestSha256"] for r in payload["resultHashes"]
              if by_hash[r["manifestSha256"]]["purpose"] == "E16"}
    _require(all(f["manifestSha256"] in agreed for f in payload["agreedFacts"]),
             "REVISION_UNAVAILABLE", "agreed E16 required")
    for key, rows in sections.items():
        for row in rows:
            _require(visible(key, row) is True, "ACCESS_DENIED", "permission changed")
    return store.submit("E26", dict(projectId=project, packageId=meta["packageId"],
                                    revision=meta["revision"], producer=meta["producer"],
                                    sha256=manifest_sha256, scope=scope, payloadSha256=root["payloadSha256"]))
