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
    extend = commands.add_parser("extend", help="Create a 120-query V2 from a published V1")
    extend.add_argument("--source", type=Path, default=dataset.DEFAULT_BASE)
    commands.add_parser("pool")
    commands.add_parser("export-review")
    commands.add_parser("export-records")
    commands.add_parser("suggest", help="Generate draft grades for the authored additions only")
    check = commands.add_parser("validate")
    check.add_argument("--require-release", action="store_true")
    commands.add_parser("publish")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = dataset.prepare(args.base, args.catalog, args.queries)
        elif args.command == "extend":
            result = dataset.extend(args.base, args.source)
        elif args.command == "suggest":
            from tools.annotate_search_calibration import annotate
            result = annotate(args.base)
        elif args.command == "validate":
            result = dataset.validate(args.base, args.require_release)
        else:
            result = {"pool": dataset.pool, "export-review": dataset.export_review,
                      "export-records": dataset.export_records, "publish": dataset.publish}[args.command](args.base)
    except (ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(1, f"{type(exc).__name__}: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
