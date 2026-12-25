"""B01 inventory and integrity checks for source trees and read-only specifications."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SPEC_COMPONENTS = {
    "Tectum-Impact-1.2": ROOT / "Tectum-Impact-1.2",
    "OpenPlant-Lab-1.2": ROOT / "OpenPlant-Lab-1.2",
    "OpenPlantLab/spec": ROOT / "OpenPlantLab" / "spec",
}
GIT_COMPONENTS = {
    "D:/Soma": Path("D:/Soma"),
    "D:/Kladis-3D": Path("D:/Kladis-3D"),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manifest_digest(files: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for relpath in sorted(files):
        digest.update(relpath.encode("utf-8"))
        digest.update(b"\0")
        digest.update(files[relpath].encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def directory_manifest(root: Path) -> dict[str, Any]:
    files: dict[str, str] = {}
    total_bytes = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relpath = path.relative_to(root).as_posix()
        files[relpath] = sha256_file(path)
        total_bytes += path.stat().st_size
    return {
        "kind": "directory",
        "path": root.as_posix(),
        "fileCount": len(files),
        "totalBytes": total_bytes,
        "manifestSha256": manifest_digest(files),
        "files": files,
    }


def git(args: list[str], cwd: Path) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        check=True,
    )
    return result.stdout.decode("utf-8", errors="strict")


def git_manifest(root: Path) -> dict[str, Any]:
    head = git(["rev-parse", "HEAD"], root).strip()
    status = git(["status", "--porcelain=v1", "-uall"], root)
    tracked = git(["ls-files", "-z"], root).split("\0")
    files: dict[str, str] = {}
    total_bytes = 0
    for relpath in sorted(name for name in tracked if name):
        path = root / relpath
        if not path.is_file():
            raise FileNotFoundError(f"Tracked file is missing: {path}")
        files[relpath] = sha256_file(path)
        total_bytes += path.stat().st_size
    return {
        "kind": "git-tracked",
        "path": root.as_posix(),
        "head": head,
        "statusPorcelain": status,
        "statusClean": status == "",
        "trackedFileCount": len(files),
        "totalBytes": total_bytes,
        "manifestSha256": manifest_digest(files),
        "files": files,
    }


def tool_version(command: list[str]) -> str:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
        )
        return (result.stdout or result.stderr).strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def capture() -> dict[str, Any]:
    components: dict[str, Any] = {}
    for name, path in SPEC_COMPONENTS.items():
        components[name] = directory_manifest(path)
    for name, path in GIT_COMPONENTS.items():
        components[name] = git_manifest(path)
    return {
        "schema": 1,
        "capturedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "host": {
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "node": tool_version(["node", "--version"]),
        },
        "components": components,
    }


def compare(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    all_equal = True
    for name, left in before["components"].items():
        right = after["components"].get(name)
        if right is None:
            results[name] = {"equal": False, "reason": "missing after snapshot"}
            all_equal = False
            continue
        left_files = left["files"]
        right_files = right.get("files", {})
        added = sorted(set(right_files) - set(left_files))
        removed = sorted(set(left_files) - set(right_files))
        changed = sorted(
            path
            for path in set(left_files) & set(right_files)
            if left_files[path] != right_files[path]
        )
        equal = (
            not added
            and not removed
            and not changed
            and left["manifestSha256"] == right["manifestSha256"]
        )
        if left.get("kind") == "git-tracked":
            equal = (
                equal
                and left.get("head") == right.get("head")
                and left.get("statusPorcelain") == right.get("statusPorcelain")
                and right.get("statusClean") is True
            )
        entry: dict[str, Any] = {
            "equal": equal,
            "beforeManifestSha256": left["manifestSha256"],
            "afterManifestSha256": right["manifestSha256"],
            "added": added,
            "removed": removed,
            "changed": changed,
        }
        if left.get("kind") == "git-tracked":
            entry["beforeHead"] = left.get("head")
            entry["afterHead"] = right.get("head")
            entry["beforeStatus"] = left.get("statusPorcelain")
            entry["afterStatus"] = right.get("statusPorcelain")
        results[name] = entry
        all_equal = all_equal and equal
    return {"allEqual": all_equal, "components": results}


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    snapshot_parser = subparsers.add_parser("snapshot")
    snapshot_parser.add_argument("--out", required=True)
    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("--before", required=True)
    verify_parser.add_argument("--after", required=True)
    verify_parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    if args.command == "snapshot":
        write_json(Path(args.out), capture())
        return 0

    before = json.loads(Path(args.before).read_text(encoding="utf-8"))
    after = json.loads(Path(args.after).read_text(encoding="utf-8"))
    report = compare(before, after)
    write_json(Path(args.out), report)
    return 0 if report["allEqual"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
