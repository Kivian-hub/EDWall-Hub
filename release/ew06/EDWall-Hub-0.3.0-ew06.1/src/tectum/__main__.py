"""Command-line entry point for the Tectum Impact scaffold."""

from __future__ import annotations

import argparse
import sys

from tectum import __version__
from tectum.core.workspace import (
    WorkspaceMapError,
    assign_data_dir,
    load_workspace_map,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tectum", description="Tectum Impact 1.2")
    parser.add_argument("--version", action="version", version=f"tectum {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)
    workspace = subparsers.add_parser("workspace", help="Workspace map checks for B01")
    workspace_sub = workspace.add_subparsers(dest="workspace_command", required=True)
    validate = workspace_sub.add_parser("validate", help="Validate a workspace map")
    validate.add_argument("map")
    assign = workspace_sub.add_parser("assign", help="Assign an isolated data directory")
    assign.add_argument("map")
    assign.add_argument("product")
    assign.add_argument("data_dir")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.workspace_command == "validate":
            data = load_workspace_map(args.map)
            print(f"OK {len(data['products'])} products")
            return 0
        if args.workspace_command == "assign":
            data = assign_data_dir(args.map, args.product, args.data_dir)
            product = next(item for item in data["products"] if item["id"] == args.product)
            print(f"ASSIGNED {args.product} -> {product['dataDir']}")
            return 0
    except WorkspaceMapError as exc:
        print(f"ERROR {exc.code}: {exc}", file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        print(f"ERROR IO: {exc}", file=sys.stderr)
        return 3
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
