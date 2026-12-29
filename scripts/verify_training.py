"""Check the Hub training kit offline, optionally against a local Contracts Git checkout."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from server.transfer import (HISTORICAL_KIT, INVENTORY_SHA256, TRAINING_KIT, TRAINING_SHA256,
                             verified_sources)


def compare_sources(folder, kit):
    provenance = json.loads((kit / "PROVENANCE.json").read_bytes())
    revision = provenance["contractsRevision"]

    def upstream(path):
        return subprocess.check_output(
            ["git", "-C", str(folder), "cat-file", "blob", f"{revision}:{path}"],
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "file"},
        )

    members = ["NOTICE", "LICENSE"] + [file.relative_to(kit).as_posix()
                                      for file in (kit / "src").rglob("*") if file.is_file()]
    for relative in members:
        if upstream(relative) != (kit / relative).read_bytes():
            raise ValueError(f"Contracts source differs: {relative}")
    path, key = provenance["baselineSource"].split("#")
    example = json.loads(upstream(path))[key]
    baseline = kit / "examples/baseline-complete"
    manifest = json.loads((baseline / "manifest.json").read_bytes())
    payload = json.loads((baseline / "data/payload.json").read_bytes())
    if any(manifest[k] != example[k] for k in ("producer", "purpose")) or payload != example["payload"]:
        raise ValueError("The baseline example differs from Contracts")
    return {"contractsRevision": revision, "identicalFiles": len(members), "equivalentBaseline": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--contracts", type=Path, help="Also compare to the pinned local Contracts Git revision")
    mode.add_argument("--historical", action="store_true", help="Verify the original external transfer kit 0.1.0 instead")
    args = parser.parse_args()
    kit = HISTORICAL_KIT if args.historical else TRAINING_KIT
    try:
        verified_sources(kit, training=not args.historical)
        result = {"kit": kit.name, "inventorySha256": INVENTORY_SHA256 if args.historical else TRAINING_SHA256}
        if args.contracts:
            result.update(compare_sources(args.contracts, kit))
        print(json.dumps(result))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
