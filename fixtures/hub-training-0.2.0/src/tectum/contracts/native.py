"""Boundary with trusted S1/S2 readers. Never execute or extract incoming files here."""
from dataclasses import dataclass
from typing import Mapping

from .validation import digest, dump, require

COUNTS = {"1.0.0": (22, 164), "2.0.0": (27, 201)}


@dataclass(frozen=True)
class NativeExport:
    """Result of decoding one representation using the pinned native dictionary.

    Each table maps typed primary-key tuples to decoded JSON-compatible rows.
    """
    project_id: str
    revision: str
    schema_version: str
    profile: str
    profile_version: str
    package_id: str
    tables: Mapping


def fingerprint(tables):
    result = {}
    for name, table in tables.items():
        require(isinstance(table, Mapping), "native.table")
        rows = []
        for key, row in table.items():
            require(type(key) is tuple and key and isinstance(row, dict), "native.key")
            rows.append((dump(key).hex(), sorted(row.items())))
        result[name] = sorted(rows)
    return digest(dump(sorted(result.items())))


def inspect(p, reader, imports, known):
    attachments = [name for name in ("data/native.zip", "data/native.xlsx") if name in p.files]
    require(len(attachments) == 1, "standard.native")
    path = attachments[0]
    fmt = "csv" if path.endswith(".zip") else "xlsx"
    require(p.attr("nativeVersion") in COUNTS, "nativeVersion", "S1 or S2", "UNSUPPORTED_SCHEMA")
    require(reader is not None, "native", "configured native decoder", "REVISION_UNAVAILABLE")
    source = reader(fmt, p.files[path])
    require(isinstance(source, NativeExport), "native")
    project = p.manifest["projectId"]
    require(source.project_id == project or imports.get(source.project_id) == project, "native.project",
            "explicit import mapping", "PROJECT_MISMATCH")
    require((source.schema_version, source.profile, source.package_id) ==
            (p.attr("nativeVersion"), p.attr("nativeProfile"), p.attr("publicationId")), "native.metadata")
    require(all(type(s) is str and s for s in (source.project_id, source.revision,
                source.package_id, source.profile, source.profile_version)), "native.metadata")
    require((len(source.tables), len(source.tables.get("Schema", {}))) == COUNTS[source.schema_version],
            "native.dictionary", "registered table and column counts", "DICTIONARY_MISMATCH")
    key = (source.project_id, source.package_id)
    identity = (source.revision, source.schema_version, source.profile, source.profile_version,
                fingerprint(source.tables))
    require(known.setdefault(key, identity) == identity, "native.package_id",
            "identical decoded rows", "IDEMPOTENCY_CONFLICT")
    p.native = dict(projectId=project, project_id=source.project_id, revision=source.revision,
                    schema_version=source.schema_version, profile=source.profile,
                    profile_version=source.profile_version, package_id=source.package_id,
                    format=fmt, sha256=digest(p.files[path]), logicalSha256=identity[-1])
