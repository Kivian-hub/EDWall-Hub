"""Minimal Hub recipient check for the E26 data-inventory training wire package."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HUB_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS_SRC = HUB_ROOT.parent / "Contracts" / "src"
if str(HUB_ROOT / "src") not in sys.path:
    sys.path.append(str(HUB_ROOT / "src"))

import tectum


def _contract_module(name: str) -> bool:
    return (name == "edwall_contracts" or name.startswith("edwall_contracts.")
            or name == "tectum.contracts" or name.startswith("tectum.contracts."))


def _load_contract_helpers():
    """Load Contracts helpers, then restore the process module state.

    Hub's pinned CT-3 tests import another edwall_contracts copy from
    .local/contracts. Leaving this verifier's imports in sys.modules would
    make those imports resolve to the working-tree Contracts package.
    """
    saved_path = list(sys.path)
    saved_modules = {name: module for name, module in list(sys.modules.items())
                     if _contract_module(name)}
    for name in saved_modules:
        del sys.modules[name]
    saved_tectum_path = list(tectum.__path__)
    had_attr = "contracts" in tectum.__dict__
    old_attr = tectum.__dict__.get("contracts")
    sys.path.insert(0, str(CONTRACTS_SRC))
    tectum.__path__.append(str(CONTRACTS_SRC / "tectum"))
    try:
        from edwall_contracts.package import inspect_package, verify_closure
        from edwall_contracts.profiles import resolve_profile
        from tectum.contracts.validation import ContractError
        return inspect_package, verify_closure, resolve_profile, ContractError
    finally:
        for name in list(sys.modules):
            if _contract_module(name):
                del sys.modules[name]
        sys.modules.update(saved_modules)
        sys.path[:] = saved_path
        tectum.__path__[:] = saved_tectum_path
        if had_attr:
            tectum.contracts = old_attr
        elif "contracts" in tectum.__dict__:
            del tectum.contracts


inspect_package, verify_closure, resolve_profile, ContractError = _load_contract_helpers()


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


def read_wire(directory: Path, *, training: bool = True, purpose: str | None = None) -> dict:
    """Read a wire directory and let Contracts validate the envelope and bytes."""
    directory = Path(directory)
    raw = (directory / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    files = {row["path"]: (directory / "files" / row["path"]).read_bytes()
             for row in manifest["files"]}
    present = {path.relative_to(directory / "files").as_posix()
               for path in (directory / "files").rglob("*") if path.is_file()}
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


def validate_inventory_details(manifest: dict, payload: dict, dependencies: list[dict]) -> dict:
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
            target = by_identity.get((manifest["projectId"], fact["packageId"], fact["revision"]))
            _require(target is not None, "AGREED_FACT_UNAVAILABLE", f"agreedFacts[{index}]")
            _require(target["manifestSha256"] == fact["manifestSha256"], "AGREED_FACT_MISMATCH",
                     f"agreedFacts[{index}]")
            matches = [value for value in target["payload"].get("values", [])
                       if value.get("status") == "agreed"
                       and value.get("objectId") == fact["objectId"]
                       and value.get("propertyId") == fact["propertyId"]
                       and value.get("decisionId") == fact["decisionId"]]
            _require(len(matches) == 1, "AGREED_FACT_NOT_FOUND", f"agreedFacts[{index}]")
            fact_values.add((fact["objectId"], fact["propertyId"], fact["decisionId"]))
        elif fact.get("kind") == "link":
            _require(set(fact) == LINK_FIELDS, "AGREED_FACT_SHAPE", f"agreedFacts[{index}]")
            target = by_identity.get((manifest["projectId"], fact["packageId"], fact["revision"]))
            _require(target is not None, "AGREED_FACT_UNAVAILABLE", f"agreedFacts[{index}]")
            _require(target["manifestSha256"] == fact["manifestSha256"], "AGREED_FACT_MISMATCH",
                     f"agreedFacts[{index}]")
            matches = [link for link in target["payload"].get("links", [])
                       if link.get("status") == "agreed"
                       and link.get("objectId") == fact["objectId"]
                       and link.get("relationId") == fact["relationId"]
                       and link.get("targetId") == fact["targetId"]
                       and link.get("decisionId") == fact["decisionId"]]
            _require(len(matches) == 1, "AGREED_FACT_NOT_FOUND", f"agreedFacts[{index}]")
            fact_links.add((fact["objectId"], fact["relationId"], fact["targetId"], fact["decisionId"]))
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
    details = validate_inventory_details(manifest, root["payload"], dependencies)
    return {"manifestSha256": root["manifestSha256"], "payloadSha256": root["payloadSha256"],
            "profile": {"kind": profile.kind, "producer": profile.producer,
                        "profileVersion": profile.profile_version, "purpose": profile.purpose,
                        "recipient": profile.recipient, "state": profile.state},
            "counts": details["counts"], "profiles": details["profiles"],
            "agreedFacts": details["agreedFacts"],
            "closure": [{"packageId": p.package_id, "revision": p.revision, "kind": p.kind,
                         "manifestSha256": p.manifest_sha256} for p in chain]}
