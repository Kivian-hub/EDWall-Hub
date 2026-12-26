"""Exchange session for one project. No activation, database or network access."""
import csv
from copy import deepcopy
from graphlib import CycleError, TopologicalSorter

from . import legacy, native
from .lineage import lineage, locators, semantics
from .logical import attributes, projections
from .transport import check_files, envelope, read_directory, write_directory
from .validation import (ContractError, MIB, SCHEMAS, digest, dump, limit, parse,
                         require, validate)


def identity(m):
    return m["projectId"], m["packageId"], m["revision"]


class Package:
    def __init__(self, manifest, raw, files):
        self.manifest = manifest
        self.raw = raw
        self.files = files
        self.sha = digest(raw)
        self.kind = manifest["kind"]
        self.partial = manifest["completeness"] == "partial"
        self.native = None
        self.applicable = False
        self.attrs = {}

    @property
    def reference(self):
        return {k: self.manifest[k] for k in ("projectId", "packageId", "revision", "kind")} | {
            "manifestSha256": self.sha}

    def attr(self, name, parent="meta"):
        return self.attrs.get((parent, name), {}).get("value")


class Exchange:
    def __init__(self, project, *, training=False, native_reader=None, imports=None, snapshot_exists=None):
        self.project = project
        self.training = training
        self.native_reader = native_reader
        self.imports = dict(imports or {})
        self.snapshot_exists = snapshot_exists
        self._packages = {}
        self._native = {}

    def read(self, source):
        return self.read_all([source])[0]

    def read_all(self, sources):
        pairs = [read_directory(s, self.project, self.training) for s in sources]
        return self._accept(pairs)

    def write(self, target, manifest, data, attachments=None):
        """Serialize with a fresh inventory. Caller supplies identity and timestamps."""
        require(isinstance(manifest, dict) and manifest.get("payloadVersion") == "1.1.0", "write", "1.1.0", "UNSUPPORTED_SCHEMA")
        files = dict(attachments or {})
        require("data/payload.json" not in files and all(type(k) is str and type(v) is bytes
                for k, v in files.items()), "attachments")
        files["data/payload.json"] = dump(data)
        entries = [dict(path=k, bytes=len(v), sha256=digest(v)) for k, v in sorted(files.items())]
        return self._accept([(dump(dict(manifest, files=entries)), files)], target)[0]

    def copy(self, target, package):
        """Replay original bytes, including whitespace, without reserialization."""
        known = self._packages.get(identity(package.manifest))
        require(known and known.raw == package.raw and known.files == package.files,
                "copy", "previously checked bytes", "DIGEST_MISMATCH")
        write_directory(target, known.raw, known.files, self.project, self.training)

    def _accept(self, pairs, target=None):
        try:
            return self._batch(pairs, target)
        except ContractError:
            raise
        except (ValueError, TypeError, KeyError, IndexError, csv.Error, OverflowError, RecursionError) as exc:
            raise ContractError(expected=f"valid contract ({type(exc).__name__}: {exc})") from exc

    def _batch(self, pairs, target):
        index = self._packages.copy()
        representations = self._native.copy()
        pending = {}
        order = []
        for raw, files in pairs:
            m = envelope(raw, self.project, self.training)
            check_files(m, files)
            key = identity(m)
            order.append(key)
            if key in index:
                require(index[key].raw == raw, "identity", "same manifest", "IDEMPOTENCY_CONFLICT")
            else:
                pending[key] = index[key] = Package(m, raw, files)
        graph = {}
        for key, p in pending.items():
            graph[key] = [identity(i) for i in p.manifest["inputs"]]
            require(all(parent in index for parent in graph[key]), "inputs", "pinned parent",
                    "REVISION_UNAVAILABLE")
        try:
            sequence = list(TopologicalSorter(graph).static_order())
        except CycleError:
            raise ContractError(locator="inputs", expected="acyclic graph") from None
        for key in sequence:
            if key not in pending:
                continue
            p = pending[key]
            parents = [index[k] for k in graph[key]]
            for q, ref in zip(parents, p.manifest["inputs"]):
                require(q.reference == ref, "inputs", "exact reference", "DIGEST_MISMATCH")
            if p.manifest["payloadVersion"] == "1.0.0":
                p.data = legacy.decode(p, parents)
                continue
            self._decode(p, parents, representations)
        if target is not None:
            p = index[order[0]]
            require(not any(r["state"] in ("exempt", "unverified") for r in p.data.get("cases", [])),
                    "cases.state")
            write_directory(target, p.raw, p.files, self.project, self.training)
        self._packages, self._native = index, representations
        return [deepcopy(index[key]) for key in order]

    def _decode(self, p, parents, representations):
        require("data/payload.json" in p.files, "payload")
        d = p.data = parse(p.files["data/payload.json"])
        validate(d, SCHEMAS[p.kind])
        for rows in d.values():
            if isinstance(rows, list):
                for row in rows:
                    limit(len(dump(row)), 16 * MIB, "record")
        meta = d["meta"]
        require(meta["mode"] == "full" or meta["mode"] == "delta" and p.kind == "delivery"
                or meta["mode"] == "selected" and p.kind == "impact", "meta.mode")
        p.demo = p.manifest["synthetic"] and self.training and meta["profile"] == "PS-01"
        p.attrs, records = attributes(d, p.demo)
        lineage(p, parents)
        semantics(p, parents)
        locators(p, parents)
        projections(d, records, p.files, parents)
        if p.kind == "standard" and not p.demo:
            native.inspect(p, self.native_reader, self.imports, representations)
        if p.kind == "links" and not p.demo:
            require(self.snapshot_exists and self.snapshot_exists(self.project, meta["snapshot"],
                    p.attr("modelRevision"), p.attr("registryRevision")), "links.snapshot",
                    "authorized immutable snapshot", "REVISION_UNAVAILABLE")
        reserved = any(r["state"] in ("exempt", "unverified") for r in d.get("cases", []))
        p.applicable = (not reserved and not p.manifest["synthetic"] and not p.partial and all(q.applicable for q in parents)
                        and not any(name.startswith("required.") for _, name in p.attrs))
