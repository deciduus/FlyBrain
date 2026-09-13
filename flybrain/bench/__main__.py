"""Command-line interface for the local FlyBrain bench."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .core import BenchRunFailed, _read_json, append_note, compare_runs, list_runs, run_plan, validate_plan


def _print(value: object) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m flybrain.bench")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run a validated plan")
    run.add_argument("plan")
    run.add_argument("--output-root")
    validate = commands.add_parser("validate", help="validate a plan without creating an attempt")
    validate.add_argument("plan")
    listing = commands.add_parser("list", help="list attempts, including failed and interrupted ones")
    listing.add_argument("--output-root")
    compare = commands.add_parser("compare", help="compare two attempt directories without choosing a winner")
    compare.add_argument("run_dir_a")
    compare.add_argument("run_dir_b")
    note = commands.add_parser("note", help="append a researcher-authored JSON note to an attempt")
    note.add_argument("run_dir")
    note.add_argument("--file", required=True, dest="note_file")
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            print(run_plan(args.plan, args.output_root))
        elif args.command == "validate":
            validated = validate_plan(args.plan)
            _print(validated["resolved"])
        elif args.command == "list":
            _print(list_runs(args.output_root))
        elif args.command == "compare":
            _print(compare_runs(args.run_dir_a, args.run_dir_b))
        elif args.command == "note":
            payload = _read_json(Path(args.note_file))
            print(append_note(args.run_dir, payload))
        return 0
    except BenchRunFailed as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"bench error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
