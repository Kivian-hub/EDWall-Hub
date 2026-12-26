"""B01 regression tests for workspace map boundaries and rollback."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tectum.core.workspace import (
    WorkspaceMapError,
    assign_data_dir,
    load_workspace_map,
    validate_workspace_map,
)

IMPACT_SRC = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = IMPACT_SRC.parent
CANONICAL_MAP = WORKSPACE_ROOT / "fixtures" / "workspace.json"


def sample_map(tmp_path: Path) -> dict:
    return {
        "schema": 1,
        "edition": "1.2",
        "reservedPorts": [7860, 7861],
        "products": [
            {
                "id": "TectumImpact.Standard",
                "dataDir": (tmp_path / "standard-data").as_posix(),
                "writeRoots": [(tmp_path / "standard-zone").as_posix()],
                "ports": [0],
            },
            {
                "id": "TectumImpact.Portal",
                "dataDir": None,
                "writeRoots": [(tmp_path / "portal-zone").as_posix()],
                "ports": [0],
            },
        ],
        "external": [
            {
                "id": "TectumAI",
                "path": "D:/Cortex",
                "dataDir": "D:/Cortex/Data",
                "identifiers": ["Tectum", "choir", "CHOIR_*", "LLMChoir"],
                "ports": [7860, 7861, 18090],
                "readOnly": True,
            }
        ],
    }


def write_map(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-m", "tectum", *args],
        cwd=IMPACT_SRC,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
        check=False,
    )


def test_canonical_workspace_map_is_valid_and_reopens_in_new_process() -> None:
    data = load_workspace_map(CANONICAL_MAP)
    ids = {item["id"] for item in data["products"]}
    assert {
        "TectumImpact.Standard",
        "TectumImpact.Portal",
        "TectumImpact.Core",
        "TectumImpact.Handover",
        "TectumImpact.Audit",
        "TectumImpact.Ready",
        "TectumImpact.Impact",
        "TectumImpact.Shell",
        "OpenPlantLab",
    } <= ids
    result = run_cli("workspace", "validate", str(CANONICAL_MAP))
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_assign_duplicate_data_dir_is_refused_before_creation(tmp_path: Path) -> None:
    data = sample_map(tmp_path)
    map_path = tmp_path / "workspace.json"
    write_map(map_path, data)
    before = map_path.read_bytes()
    shared = tmp_path / "standard-data"
    result = run_cli(
        "workspace",
        "assign",
        str(map_path),
        "TectumImpact.Portal",
        str(shared),
    )
    assert result.returncode == 3
    assert "DATA_DIR_CONFLICT" in result.stderr
    assert not shared.exists()
    assert map_path.read_bytes() == before


def test_seeded_duplicate_data_dir_rejected_without_creating_target(tmp_path: Path) -> None:
    data = sample_map(tmp_path)
    shared = (tmp_path / "shared-data").as_posix()
    data["products"][0]["dataDir"] = shared
    data["products"][1]["dataDir"] = shared
    map_path = tmp_path / "workspace.json"
    write_map(map_path, data)
    result = run_cli("workspace", "validate", str(map_path))
    assert result.returncode == 3
    assert "DATA_DIR_CONFLICT" in result.stderr
    assert not Path(shared).exists()


def test_nested_data_dirs_are_rejected(tmp_path: Path) -> None:
    data = sample_map(tmp_path)
    data["products"][1]["dataDir"] = (tmp_path / "standard-data" / "nested").as_posix()
    with pytest.raises(WorkspaceMapError) as error:
        validate_workspace_map(data)
    assert error.value.exit_code == 3
    assert error.value.code == "DATA_DIR_CONFLICT"


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("dataDir", "D:/Cortex/Data/new-product", "DATA_DIR_OVERLAP"),
        ("id", "Tectum", "IDENTIFIER_COLLISION"),
        ("ports", [7860], "PORT_COLLISION"),
    ],
)
def test_existing_tectum_ai_identifiers_are_protected(
    tmp_path: Path,
    field: str,
    value: object,
    code: str,
) -> None:
    data = sample_map(tmp_path)
    data["products"][1][field] = value
    with pytest.raises(WorkspaceMapError) as error:
        validate_workspace_map(data)
    assert error.value.exit_code == 3
    assert error.value.code == code


def test_valid_assignment_persists_and_reopens(tmp_path: Path) -> None:
    data = sample_map(tmp_path)
    map_path = tmp_path / "workspace.json"
    write_map(map_path, data)
    portal_dir = tmp_path / "portal-data"
    updated = assign_data_dir(map_path, "TectumImpact.Portal", portal_dir)
    portal = next(item for item in updated["products"] if item["id"] == "TectumImpact.Portal")
    assert portal["dataDir"] == portal_dir.resolve().as_posix()
    assert portal_dir.is_dir()
    assert not (tmp_path / "standard-data").exists()
    result = run_cli("workspace", "validate", str(map_path))
    assert result.returncode == 0, result.stderr


def test_rollback_removes_only_test_configuration(tmp_path: Path) -> None:
    canonical_before = CANONICAL_MAP.read_bytes()
    test_map = tmp_path / "workspace.json"
    data = sample_map(tmp_path)
    write_map(test_map, data)
    assert test_map.exists()
    test_map.unlink()
    assert not test_map.exists()
    assert CANONICAL_MAP.read_bytes() == canonical_before
    result = run_cli("workspace", "validate", str(CANONICAL_MAP))
    assert result.returncode == 0, result.stderr


def test_windows_trailing_dot_and_space_aliases_conflict(tmp_path: Path) -> None:
    data = sample_map(tmp_path)
    data["products"][0]["dataDir"] = (tmp_path / "current").as_posix()
    data["products"][1]["dataDir"] = (tmp_path / "current.").as_posix()
    with pytest.raises(WorkspaceMapError) as error:
        validate_workspace_map(data)
    assert error.value.exit_code == 3
    assert error.value.code == "DATA_DIR_CONFLICT"

    data["products"][1]["dataDir"] = (tmp_path / "current ").as_posix()
    with pytest.raises(WorkspaceMapError) as error:
        validate_workspace_map(data)
    assert error.value.exit_code == 3
    assert error.value.code == "DATA_DIR_CONFLICT"


def test_fixed_port_collision_between_products_is_rejected(tmp_path: Path) -> None:
    data = sample_map(tmp_path)
    data["products"][0]["ports"] = [54001]
    data["products"][1]["ports"] = [54001]
    with pytest.raises(WorkspaceMapError) as error:
        validate_workspace_map(data)
    assert error.value.exit_code == 3
    assert error.value.code == "PORT_COLLISION"


def test_repeated_zero_ports_are_allowed(tmp_path: Path) -> None:
    data = sample_map(tmp_path)
    data["products"][0]["ports"] = [0, 0]
    data["products"][1]["ports"] = [0]
    validate_workspace_map(data)


def test_assign_failure_preserves_map_bytes(tmp_path: Path) -> None:
    data = sample_map(tmp_path)
    map_path = tmp_path / "workspace.json"
    write_map(map_path, data)
    before = map_path.read_bytes()
    occupied = tmp_path / "occupied"
    occupied.write_bytes(b"B01")
    for target in (occupied, occupied / "child"):
        result = run_cli(
            "workspace",
            "assign",
            str(map_path),
            "TectumImpact.Portal",
            str(target),
        )
        assert result.returncode == 3
        assert map_path.read_bytes() == before
        assert occupied.read_bytes() == b"B01"
    reopen = run_cli("workspace", "validate", str(map_path))
    assert reopen.returncode == 0, reopen.stderr


def test_assign_alias_of_existing_data_dir_refused(tmp_path: Path) -> None:
    data = sample_map(tmp_path)
    map_path = tmp_path / "workspace.json"
    write_map(map_path, data)
    before = map_path.read_bytes()
    alias = tmp_path / "standard-data."
    result = run_cli(
        "workspace",
        "assign",
        str(map_path),
        "TectumImpact.Portal",
        str(alias),
    )
    assert result.returncode == 3
    assert "DATA_DIR_CONFLICT" in result.stderr
    assert map_path.read_bytes() == before


def _make_junction(link: Path, target: Path) -> None:
    try:
        import _winapi
    except ImportError:  # pragma: no cover - non-Windows hosts
        link.symlink_to(target, target_is_directory=True)
        return
    _winapi.CreateJunction(str(target), str(link))


def test_extended_path_alias_is_rejected_by_validate_and_assign(tmp_path: Path) -> None:
    real = tmp_path / "storage"
    real.mkdir()
    data = sample_map(tmp_path)
    data["products"][0]["dataDir"] = real.as_posix()
    data["products"][1]["dataDir"] = "\\\\?\\" + str(real)
    with pytest.raises(WorkspaceMapError) as error:
        validate_workspace_map(data)
    assert error.value.exit_code == 3
    assert error.value.code == "DATA_DIR_CONFLICT"

    data = sample_map(tmp_path)
    data["products"][0]["dataDir"] = real.as_posix()
    map_path = tmp_path / "workspace.json"
    write_map(map_path, data)
    before = map_path.read_bytes()
    result = run_cli(
        "workspace",
        "assign",
        str(map_path),
        "TectumImpact.Portal",
        "\\\\?\\" + str(real),
    )
    assert result.returncode == 3
    assert "DATA_DIR_CONFLICT" in result.stderr
    assert map_path.read_bytes() == before


def test_junction_alias_of_existing_data_dir_is_rejected(tmp_path: Path) -> None:
    real = tmp_path / "storage"
    real.mkdir()
    link = tmp_path / "mirror"
    _make_junction(link, real)
    try:
        data = sample_map(tmp_path)
        data["products"][0]["dataDir"] = real.as_posix()
        data["products"][1]["dataDir"] = link.as_posix()
        with pytest.raises(WorkspaceMapError) as error:
            validate_workspace_map(data)
        assert error.value.exit_code == 3
        assert error.value.code == "DATA_DIR_CONFLICT"

        data = sample_map(tmp_path)
        data["products"][0]["dataDir"] = real.as_posix()
        map_path = tmp_path / "workspace.json"
        write_map(map_path, data)
        before = map_path.read_bytes()
        result = run_cli(
            "workspace",
            "assign",
            str(map_path),
            "TectumImpact.Portal",
            str(link),
        )
        assert result.returncode == 3
        assert "DATA_DIR_CONFLICT" in result.stderr
        assert map_path.read_bytes() == before
    finally:
        if link.is_symlink():
            link.unlink()
        elif link.exists():
            link.rmdir()


def test_junction_child_conflict_refused_before_creating_directory(tmp_path: Path) -> None:
    real = tmp_path / "storage"
    real.mkdir()
    link = tmp_path / "mirror"
    _make_junction(link, real)
    try:
        future = real / "newdb"
        data = sample_map(tmp_path)
        data["products"][0]["dataDir"] = future.as_posix()
        data["products"][1]["dataDir"] = (link / "newdb").as_posix()
        with pytest.raises(WorkspaceMapError) as error:
            validate_workspace_map(data)
        assert error.value.exit_code == 3
        assert error.value.code == "DATA_DIR_CONFLICT"

        data = sample_map(tmp_path)
        data["products"][0]["dataDir"] = future.as_posix()
        map_path = tmp_path / "workspace.json"
        write_map(map_path, data)
        before = map_path.read_bytes()
        result = run_cli(
            "workspace",
            "assign",
            str(map_path),
            "TectumImpact.Portal",
            str(link / "newdb"),
        )
        assert result.returncode == 3
        assert "DATA_DIR_CONFLICT" in result.stderr
        assert not future.exists()
        assert map_path.read_bytes() == before
    finally:
        if link.is_symlink():
            link.unlink()
        elif link.exists():
            link.rmdir()


def test_distinct_paths_through_junction_are_allowed(tmp_path: Path) -> None:
    real = tmp_path / "storage"
    real.mkdir()
    link = tmp_path / "mirror"
    _make_junction(link, real)
    try:
        data = sample_map(tmp_path)
        data["products"][0]["dataDir"] = (real / "audit").as_posix()
        map_path = tmp_path / "workspace.json"
        write_map(map_path, data)
        target = link / "ready"
        updated = assign_data_dir(map_path, "TectumImpact.Portal", target)
        portal = next(item for item in updated["products"] if item["id"] == "TectumImpact.Portal")
        assert Path(portal["dataDir"]) == target
        assert (real / "ready").is_dir()
        assert Path(portal["dataDir"]).samefile(real / "ready")
        result = run_cli("workspace", "validate", str(map_path))
        assert result.returncode == 0, result.stderr
        (real / "ready").rmdir()
    finally:
        if link.is_symlink():
            link.unlink()
        elif link.exists():
            link.rmdir()
