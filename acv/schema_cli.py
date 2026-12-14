"""Expose versioned JSON Schemas from the installed package."""
import argparse
from importlib.resources import files


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="acv schema", description=__doc__)
    parser.add_argument("name", choices=("contract", "evidence", "report"))
    args = parser.parse_args(argv)
    print(files("acv").joinpath("schemas", f"{args.name}-v1.json").read_text(encoding="utf-8"), end="")
    return 0
