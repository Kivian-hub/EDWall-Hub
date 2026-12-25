"""Local Hub transfer endpoint backed by the pinned CT-3 demo kit."""
import json
import sys
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
from pathlib import Path, PurePosixPath

import tectum


INVENTORY_SHA256 = "3305a8a3c7b6670fa995a3c342a726cc23baee83c31c6dca88a8b6267f324b35"
RECIPIENTS = ("handover-a", "handover-b")
SLOT = "active-baseline"


def verified_sources(kit):
    inventory = (kit / "SHA256SUMS").read_bytes()
    if sha256(inventory).hexdigest() != INVENTORY_SHA256:
        raise ValueError("CT-3 inventory is not the published 0.1.0 inventory")
    manifest = {}
    for line in inventory.decode("utf-8").splitlines():
        digest, relative = line.split("  ", 1)
        path = PurePosixPath(relative)
        if path.is_absolute() or ".." in path.parts or "\\" in relative or ":" in relative:
            raise ValueError("Invalid inventory path")
        if relative.startswith(("src/", "examples/baseline-complete/")):
            candidate = kit / relative
            if candidate.resolve() != candidate or sha256(candidate.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Invalid CT-3 member: {relative}")
            manifest[relative] = digest
    sources = kit / "src"
    actual = {p.relative_to(kit).as_posix() for p in sources.rglob("*") if p.is_file()}
    if actual != {p for p in manifest if p.startswith("src/")}:
        raise ValueError("CT-3 source inventory mismatch")
    return sources


def load_contracts(sources):
    # Hub owns tectum.core. CT-3 supplies tectum.contracts only.
    sys.dont_write_bytecode = True
    for paths, path in ((sys.path, sources), (tectum.__path__, sources / "tectum")):
        if str(path) not in paths:
            paths.append(str(path))
    modules = tuple(import_module(name) for name in (
        "edwall_contracts.transfer", "edwall_contracts.package", "tectum.contracts.validation",
    ))
    if any(not Path(module.__file__).resolve().is_relative_to(sources) for module in modules):
        raise ValueError("CT-3 import did not resolve to the pinned copy")
    return modules


def as_reference(package):
    return dict(projectId=package.project_id, packageId=package.package_id, revision=package.revision,
                kind=package.kind, manifestSha256=package.manifest_sha256)


class LocalTransfer:
    def __init__(self, accounts, kit):
        kit = kit.resolve(strict=True)
        sources = verified_sources(kit)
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
            if package.partial:
                raise ValueError("The local transfer example must be complete")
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

        return dict(projectId=self.project, slot=SLOT, packages=list(self.packages.values()),
                    publication=self.publication,
                    recipients={key: self.store.transact(self.project, key, entry) for key in RECIPIENTS})
