"""Workspace map loading, collision checks and isolated data-dir assignment."""

from __future__ import annotations

import fnmatch
import json
import ntpath
import os
from pathlib import Path
from typing import Any


class WorkspaceMapError(Exception):
    """Validation or conflict error with a CLI-compatible exit code."""

    def __init__(self, code: str, message: str, exit_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code


def _strip_segment(segment: str) -> str:
    # Windows ignores trailing dots and spaces in path components.
    return segment.rstrip(" .")


def _strip_extended_prefix(path: str) -> str:
    # Remove the Win32 extended-length prefix so paths compare with ordinary ones.
    if path.startswith("\\\\?\\"):
        rest = path[4:]
        if rest[:4].lower() == "unc\\":
            return "\\\\" + rest[4:]
        return rest
    return path


def _clean_parts(path: str) -> tuple[str, str]:
    drive, rest = ntpath.splitdrive(path)
    parts = [_strip_segment(part) for part in rest.split("\\")]
    return drive, "\\".join(part for part in parts if part)


def _absolute(path: str) -> bool:
    # Maps also describe Windows workspaces when validated on a POSIX host.
    return os.path.isabs(path) or ntpath.isabs(path)


def _norm(path: str) -> str:
    raw = _strip_extended_prefix(path.replace("/", "\\"))
    drive, cleaned = _clean_parts(ntpath.normpath(raw))
    base = drive + ("\\" + cleaned if cleaned else "\\")
    try:
        # Resolve junctions, symlinks and short names on the existing prefix;
        # os.path.realpath also keeps not-yet-created descendants consistent.
        native = base.replace("\\", os.sep) if not drive else base
        resolved = os.path.realpath(native)
    except OSError:
        resolved = base
    resolved = _strip_extended_prefix(ntpath.normpath(resolved.replace("/", "\\")))
    resolved_drive, resolved_cleaned = _clean_parts(resolved)
    if resolved_cleaned:
        return ntpath.normcase(resolved_drive + "\\" + resolved_cleaned)
    return ntpath.normcase(resolved_drive + "\\")


def _overlap(left: str, right: str) -> bool:
    left_norm = _norm(left)
    right_norm = _norm(right)
    if left_norm == right_norm:
        return True
    left_prefix = left_norm if left_norm.endswith("\\") else left_norm + "\\"
    right_prefix = right_norm if right_norm.endswith("\\") else right_norm + "\\"
    return left_norm.startswith(right_prefix) or right_norm.startswith(left_prefix)


def _as_list(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise WorkspaceMapError("INVALID_MAP", f"{field} must be a list of strings", 2)
    return value


def _validate_data_dir(value: Any, owner: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise WorkspaceMapError("INVALID_MAP", f"{owner} dataDir must be a path or null", 2)
    if not _absolute(value):
        raise WorkspaceMapError("INVALID_MAP", f"{owner} dataDir must be absolute: {value}", 2)
    return value


def validate_workspace_map(data: Any) -> None:
    if not isinstance(data, dict):
        raise WorkspaceMapError("INVALID_MAP", "Workspace map must be a JSON object", 2)
    products = data.get("products")
    if not isinstance(products, list) or not products:
        raise WorkspaceMapError("INVALID_MAP", "products must be a non-empty list", 2)
    external = data.get("external", [])
    if not isinstance(external, list):
        raise WorkspaceMapError("INVALID_MAP", "external must be a list", 2)
    reserved_ports = data.get("reservedPorts", [])
    if not isinstance(reserved_ports, list) or not all(
        isinstance(port, int) and not isinstance(port, bool) and port > 0
        for port in reserved_ports
    ):
        raise WorkspaceMapError("INVALID_MAP", "reservedPorts must be positive integers", 2)

    external_identifiers: list[str] = []
    external_paths: list[str] = []
    external_ports: set[int] = set(reserved_ports)
    for index, item in enumerate(external):
        if not isinstance(item, dict):
            raise WorkspaceMapError("INVALID_MAP", f"external[{index}] must be an object", 2)
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            raise WorkspaceMapError("INVALID_MAP", f"external[{index}].id is required", 2)
        identifiers = _as_list(item.get("identifiers"), f"external[{index}].identifiers")
        external_identifiers.extend([item_id, *identifiers])
        if item.get("dataDir"):
            external_paths.append(_validate_data_dir(item["dataDir"], f"external[{index}]") or "")
        if item.get("path"):
            if not isinstance(item["path"], str) or not _absolute(item["path"]):
                raise WorkspaceMapError("INVALID_MAP", f"external[{index}].path must be absolute", 2)
            external_paths.append(item["path"])
        ports = item.get("ports", [])
        if not isinstance(ports, list) or not all(
            isinstance(port, int) and not isinstance(port, bool) and port > 0
            for port in ports
        ):
            raise WorkspaceMapError("INVALID_MAP", f"external[{index}].ports must be positive integers", 2)
        external_ports.update(ports)

    seen_ids: set[str] = set()
    used_product_ports: set[int] = set()
    data_dirs: list[tuple[str, str]] = []
    for index, product in enumerate(products):
        if not isinstance(product, dict):
            raise WorkspaceMapError("INVALID_MAP", f"products[{index}] must be an object", 2)
        product_id = product.get("id")
        if not isinstance(product_id, str) or not product_id.strip():
            raise WorkspaceMapError("INVALID_MAP", f"products[{index}].id is required", 2)
        key = product_id.casefold()
        if key in seen_ids:
            raise WorkspaceMapError("DUPLICATE_ID", f"Duplicate product id: {product_id}", 3)
        seen_ids.add(key)
        product_identifiers = [product_id, *_as_list(product.get("identifiers"), f"{product_id}.identifiers")]
        for identifier in product_identifiers:
            for external_identifier in external_identifiers:
                if fnmatch.fnmatch(identifier.casefold(), external_identifier.casefold()):
                    raise WorkspaceMapError(
                        "IDENTIFIER_COLLISION",
                        f"{product_id} identifier {identifier!r} collides with external {external_identifier!r}",
                        3,
                    )
        data_dir = _validate_data_dir(product.get("dataDir"), product_id)
        if data_dir is not None:
            for external_path in external_paths:
                if _overlap(data_dir, external_path):
                    raise WorkspaceMapError(
                        "DATA_DIR_OVERLAP",
                        f"{product_id} dataDir overlaps external path: {data_dir}",
                        3,
                    )
            data_dirs.append((product_id, data_dir))
        for write_root in _as_list(product.get("writeRoots"), f"{product_id}.writeRoots"):
            if not _absolute(write_root):
                raise WorkspaceMapError("INVALID_MAP", f"{product_id} writeRoot must be absolute", 2)
            for external_path in external_paths:
                if _overlap(write_root, external_path):
                    raise WorkspaceMapError(
                        "WRITE_ROOT_OVERLAP",
                        f"{product_id} writeRoot overlaps external path: {write_root}",
                        3,
                    )
        ports = product.get("ports", [])
        if not isinstance(ports, list) or not all(
            isinstance(port, int) and not isinstance(port, bool) and port >= 0
            for port in ports
        ):
            raise WorkspaceMapError("INVALID_MAP", f"{product_id}.ports must be non-negative integers", 2)
        for port in ports:
            if port == 0:
                continue
            if port in external_ports:
                raise WorkspaceMapError(
                    "PORT_COLLISION",
                    f"{product_id} uses reserved port {port}",
                    3,
                )
            if port in used_product_ports:
                raise WorkspaceMapError(
                    "PORT_COLLISION",
                    f"{product_id} reuses fixed port {port}",
                    3,
                )
            used_product_ports.add(port)

    for left_index, (left_id, left_dir) in enumerate(data_dirs):
        for right_id, right_dir in data_dirs[left_index + 1 :]:
            if _overlap(left_dir, right_dir):
                raise WorkspaceMapError(
                    "DATA_DIR_CONFLICT",
                    f"{left_id} and {right_id} share or nest dataDir: {left_dir} / {right_dir}",
                    3,
                )


def load_workspace_map(path: str | os.PathLike[str]) -> dict[str, Any]:
    map_path = Path(path)
    try:
        data = json.loads(map_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise WorkspaceMapError("MAP_NOT_FOUND", f"Workspace map not found: {map_path}", 2) from exc
    except json.JSONDecodeError as exc:
        raise WorkspaceMapError("INVALID_JSON", f"Invalid workspace map JSON: {exc}", 2) from exc
    validate_workspace_map(data)
    return data


def _write_map(path: Path, data: dict[str, Any]) -> None:
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    os.replace(temp, path)


def assign_data_dir(
    map_path: str | os.PathLike[str],
    product_id: str,
    data_dir: str | os.PathLike[str],
) -> dict[str, Any]:
    path = Path(map_path)
    data = load_workspace_map(path)
    product = next(
        (item for item in data["products"] if item.get("id") == product_id),
        None,
    )
    if product is None:
        raise WorkspaceMapError("UNKNOWN_PRODUCT", f"Unknown product: {product_id}", 2)
    raw = os.fspath(data_dir)
    if os.name == "posix":
        # A Win32 prefix must not turn an absolute POSIX alias into a relative folder.
        raw = _strip_extended_prefix(raw)
        if "\\" in raw or ntpath.splitdrive(raw)[0]:
            raise WorkspaceMapError("INVALID_PATH", "Use a native directory for assignment", 2)
    absolute = os.path.abspath(raw)
    if not _absolute(absolute):
        raise WorkspaceMapError("INVALID_PATH", f"Data directory must be absolute: {data_dir}", 2)
    candidate = absolute.replace("\\", "/")
    product["dataDir"] = candidate
    validate_workspace_map(data)
    target = Path(absolute)
    existed = target.exists()
    target.mkdir(parents=True, exist_ok=True)
    try:
        _write_map(path, data)
    except OSError:
        if not existed:
            try:
                target.rmdir()
            except OSError:
                pass
        raise
    return data
