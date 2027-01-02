"""The desktop launcher only selects local files and starts the existing project tools."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from windows_projects import existing, setup_files


def inventory(tmp_path, project="NPS"):
    folder = tmp_path / "Мои документы" / project
    folder.mkdir(parents=True)
    item = folder / "SHA256SUMS.txt"
    item.touch()
    return item


def test_windows_separate_areas_and_no_replacement(tmp_path):
    file = inventory(tmp_path)
    db, args = setup_files("Supply", file, tmp_path)
    assert db == tmp_path / "NPS-Supply.sqlite3"
    assert Path(args[0]).name == "setup_supply.py"
    assert args[1:] == [str(file.parent), str(db)]
    db.write_bytes(b"existing workspace")
    with pytest.raises(FileExistsError):
        setup_files("Supply", file, tmp_path)
    assert existing(tmp_path, db).read_bytes() == b"existing workspace"
    second, args = setup_files("Exchange", file, tmp_path)
    assert db != second and not second.exists() and args[-1] == "--dispatch"
    assert Path(args[0]).name == "setup_reports.py"


def test_windows_inventory_for_correct_project_only(tmp_path):
    file = inventory(tmp_path, "KOT")
    for wrong in ("NPS", "KOT"):
        index = tmp_path / "Review" / wrong / "index.json"
        index.parent.mkdir(parents=True)
        index.touch()
        if wrong == file.parent.name:
            db, args = setup_files("Analytics", file, tmp_path, index)
            assert args[1:] == [str(file.parent), str(index.parent), str(db)]
        else:
            with pytest.raises(ValueError):
                setup_files("Analytics", file, tmp_path, index)
    with pytest.raises(ValueError):
        setup_files("Analytics", file, tmp_path)
    with pytest.raises(ValueError):
        setup_files("Supply", index, tmp_path)
    with pytest.raises(ValueError):
        existing(tmp_path, file)
    external = file.parent / "other.sqlite3"
    external.touch()
    with pytest.raises(ValueError):
        existing(tmp_path, external)
    with pytest.raises(FileNotFoundError):
        existing(tmp_path, tmp_path / "missing.sqlite3")
