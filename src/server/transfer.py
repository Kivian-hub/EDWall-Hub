"""Local Hub transfer endpoint backed by the independently pinned training and historical kits."""
import json
import sys
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
from pathlib import Path, PurePosixPath

import tectum

from portable.build import ROOT


INVENTORY_SHA256 = "3305a8a3c7b6670fa995a3c342a726cc23baee83c31c6dca88a8b6267f324b35"
TRAINING_SHA256 = "7e86b332c263853a384a1aeff79b36dc165c47d07f1501792390b6f4a32a9b4f"
TRAINING_KIT = ROOT / "fixtures/hub-training-0.2.0"
HISTORICAL_KIT = ROOT / ".local/contracts/ct3-0.1.0"
RECIPIENTS = ("handover-a", "handover-b")
SLOT = "active-baseline"


def verified_sources(kit, *, training=False):
    """Default to the original CT-3 pin. Never fall back from one pin to another."""
    kit = Path(kit).absolute()
    path = kit / "SHA256SUMS"
    if path.resolve() != path:
        raise ValueError("Redirected kit inventory")
    if not path.is_file():
        raise ValueError("The transfer kit inventory is missing. Check that the complete kit is installed.")
    inventory = path.read_bytes()
    expected = TRAINING_SHA256 if training else INVENTORY_SHA256
    if sha256(inventory).hexdigest() != expected:
        if training:
            raise ValueError("Hub training 0.2.0 inventory mismatch")
        raise ValueError("Transfer kit inventory is not the published 0.1.0 inventory")
    manifest = set()
    for line in inventory.decode("utf-8").splitlines():
        digest, relative = line.split("  ", 1)
        path = PurePosixPath(relative)
        if path.is_absolute() or ".." in path.parts or "\\" in relative or ":" in relative:
            raise ValueError("Invalid inventory path")
        if training or relative.startswith(("src/", "examples/baseline-complete/")):
            candidate = kit / relative
            if candidate.resolve() != candidate or sha256(candidate.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Invalid kit member: {relative}")
            manifest.add(relative)
    sources = kit / "src"
    root = kit if training else sources
    actual = set()
    for entry in root.rglob("*"):
        if entry.is_symlink() or entry.resolve() != entry:
            raise ValueError("Redirected kit member")
        if entry.is_file():
            actual.add(entry.relative_to(kit).as_posix())
    expected_files = manifest | {"SHA256SUMS"} if training else {p for p in manifest if p.startswith("src/")}
    if actual != expected_files:
        raise ValueError("Kit file inventory mismatch")
    return sources


def _check_origins(sources):
    for name, module in tuple(sys.modules.items()):
        if name.split(".")[0] == "edwall_contracts" or name == "tectum.contracts" or name.startswith("tectum.contracts."):
            origin = getattr(module, "__file__", None)
            if not origin or not Path(origin).resolve().is_relative_to(sources):
                raise ValueError(f"Import outside the pinned kit: {name}")


def load_contracts(sources):
    # Reject a previously loaded provider before importing any additional helpers.
    _check_origins(sources)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(sources))
    tectum.__path__.insert(0, str(sources / "tectum"))
    try:
        modules = tuple(import_module(name) for name in (
            "edwall_contracts.transfer", "edwall_contracts.package", "tectum.contracts.validation",
        ))
        import_module("edwall_contracts.delivery")
        _check_origins(sources)
        return modules
    finally:
        tectum.__path__.remove(str(sources / "tectum"))
        sys.path.remove(str(sources))
        sys.dont_write_bytecode = previous


def training_contracts():
    return load_contracts(verified_sources(TRAINING_KIT, training=True))


def as_reference(package):
    return dict(projectId=package.project_id, packageId=package.package_id, revision=package.revision,
                kind=package.kind, manifestSha256=package.manifest_sha256)


class LocalTransfer:
    def __init__(self, accounts, kit):
        training = kit == TRAINING_KIT
        sources = verified_sources(kit, training=training)
        self.kit_name = TRAINING_KIT.name if training else "CT-3 0.1.0"
        self.accounts = accounts
        self.library, packages, validation = load_contracts(sources)
        self.contract_error = validation.ContractError
        self.store = self.library.SQLiteTransferStore(accounts.database)
        example = kit / "examples/baseline-complete"
        raw = (example / "manifest.json").read_bytes()
        manifest = json.loads(raw)
        self.publication = {"producer": manifest["producer"], "purpose": manifest["purpose"],
                            "files": manifest["files"]}
        files = {row["path"]: (example / row["path"]).read_bytes() for row in manifest["files"]}
        self.project = manifest["projectId"]
        self.packages = {}
        for candidate in (raw, json.dumps(dict(manifest, revision="R2"), sort_keys=True).encode("utf8")):
            package = packages.inspect_package(candidate, files, project_id=self.project, purpose="E29", training=True)
            if not package.synthetic or package.partial:
                raise ValueError("The local transfer example must be synthetic and complete")
            self.packages[package.revision] = as_reference(package)

    def allowed(self, actor):
        return self.accounts.role(actor) == "coordinator"

    def command(self, actor, body):
        if (body.get("projectId") != self.project or body.get("recipientId") not in RECIPIENTS
                or body.get("slot") != SLOT):
            raise self.contract_error("ACCESS_DENIED", "operation")
        return self.library.execute(
            self.store, body, actor=actor,
            authorize=lambda *_: self.allowed(actor),
            verify=lambda _request, _actor, ref: self.packages.get(ref["revision"]) == ref,
            clock=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )

    def catalog(self, actor):
        def entry(state):
            if not self.allowed(actor):
                raise self.contract_error("ACCESS_DENIED", "operation")
            return ({
                "active": state["slots"].get(SLOT, {"generation": 0, "active": None}),
                "transfers": {key: value["status"] for key, value in state["transfers"].items()},
                "references": {key: value["reference"] for key, value in state["transfers"].items()},
                "receipts": [item["receipt"] for item in state["requests"].values()],
            }, False)

        return dict(kit=self.kit_name, projectId=self.project, slot=SLOT, packages=list(self.packages.values()),
                    publication=self.publication,
                    recipients={key: self.store.transact(self.project, key, entry) for key in RECIPIENTS})
