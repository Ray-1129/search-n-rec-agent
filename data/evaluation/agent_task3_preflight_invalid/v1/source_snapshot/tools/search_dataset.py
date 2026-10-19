"""CLI for independently reviewed search relevance data."""
import argparse
import json
from pathlib import Path

from evaluation import search_dataset as dataset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=dataset.DEFAULT_BASE)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--catalog", type=Path, default=dataset.PRODUCTS)
    prepare.add_argument("--queries", type=Path)
    commands.add_parser("pool")
    commands.add_parser("export-review")
    check = commands.add_parser("validate")
    check.add_argument("--require-release", action="store_true")
    commands.add_parser("publish")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = dataset.prepare(args.base, args.catalog, args.queries)
        elif args.command == "validate":
            result = dataset.validate(args.base, args.require_release)
        else:
            result = {"pool": dataset.pool, "export-review": dataset.export_review, "publish": dataset.publish}[args.command](args.base)
    except (ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(1, f"{type(exc).__name__}: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
