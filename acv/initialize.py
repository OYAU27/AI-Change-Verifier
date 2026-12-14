"""Create an explicit, reviewable contract without overwriting files."""
import argparse
import json
from pathlib import Path
import sys

from .contract import load, validate_path
from .git import VerificationError


def initialize(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="acv init", description=__doc__)
    parser.add_argument("--output", default=".acv.json")
    parser.add_argument("--require", action="append", required=True, metavar="PATH",
                        help="require a regular file to exist; repeatable")
    parser.add_argument("--allow", action="append", metavar="PATTERN")
    parser.add_argument("--protect", action="append", default=[], metavar="PATTERN")
    args = parser.parse_args(argv)
    try:
        paths = [validate_path(path) for path in args.require]
        if len(set(paths)) != len(paths):
            raise VerificationError("duplicate required paths")
        contract: dict[str, object] = {"version": 1, "protect": args.protect,
                    "requirements": [{"id": f"file-{index}", "kind": "exists", "path": path}
                                     for index, path in enumerate(paths, 1)]}
        if args.allow is not None:
            contract["allow"] = args.allow
        raw = json.dumps(contract, ensure_ascii=True, indent=2) + "\n"
        load(raw.encode("utf-8"))
        with Path(args.output).open("x", encoding="utf-8") as stream:
            stream.write(raw)
        print("Review and commit the contract in an approved baseline before implementation.")
        return 0
    except (VerificationError, OSError, ValueError) as exc:
        print(f"acv init: {exc}", file=sys.stderr)
        return 3
