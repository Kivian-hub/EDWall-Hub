"""Verify that docs/EW-08-SBOM-HUB.json stays synchronized with tracked files."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_hub_sbom_matches_tracked_files() -> None:
    proc = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts" / "build_sbom.py"), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Hub SBOM out of date: {proc.stdout} {proc.stderr}"
