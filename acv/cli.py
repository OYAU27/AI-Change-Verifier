"""Command-line interface for ACV."""
import argparse
import json
import sys

from . import __version__
from .git import VerificationError
from .verifier import verify
from .initialize import initialize
from .reporting import sarif
from .html_report import render
from .observer import main as observe_main
from .schema_cli import main as schema_main


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "demo":
        from .demo import main as demo_main
        return demo_main(argv[1:])
    if argv and argv[0] == "init":
        return initialize(argv[1:])
    if argv and argv[0] == "observe":
        return observe_main(argv[1:])
    if argv and argv[0] == "schema":
        return schema_main(argv[1:])
    if argv and argv[0] == "attest":
        from .attestation import main as attest_main
        return attest_main(argv[1:])
    if argv and argv[0] == "observe-container":
        from .container_observer import main as container_main
        return container_main(argv[1:])
    if argv and argv[0] == "desktop":
        desktop_parser = argparse.ArgumentParser(prog="acv desktop", description="Read-only desktop verification")
        desktop_parser.parse_args(argv[1:])
        try:
            from .desktop import main as desktop_main
            return desktop_main()
        except (ImportError, RuntimeError, OSError) as exc:
            print(f"acv desktop: {exc}", file=sys.stderr)
            return 3
    if argv and argv[0] == "verify":
        argv = argv[1:]
    parser = argparse.ArgumentParser(description=__doc__, epilog="Commands: demo, verify, init, schema, desktop, observe, observe-container, attest. Use acv COMMAND --help for details.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--base", required=True, help="approved baseline commit")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--contract", default=".acv.json")
    parser.add_argument("--output", help="new report file; never overwritten")
    parser.add_argument("--evidence", help="external runtime observation JSON")
    parser.add_argument("--evidence-sha256", help="independently trusted SHA-256 of observations")
    parser.add_argument("--format", choices=("json", "sarif", "html"), default="json")
    args = parser.parse_args(argv)
    try:
        report = verify(args.repo, args.base, args.head, args.contract,
                        evidence_path=args.evidence, evidence_sha256=args.evidence_sha256)
        document = sarif(report) if args.format == "sarif" else report
        result = render(report) if args.format == "html" else (
            json.dumps(document, indent=2, ensure_ascii=True, sort_keys=True) + "\n"
        )
        if args.output:
            with open(args.output, "x", encoding="utf-8") as stream:
                stream.write(result)
        if args.format == "html" and args.output:
            print(f"HTML report saved: {args.output}")
        else:
            sys.stdout.write(result)
        return {"pass": 0, "fail": 1, "unverified": 2}[report["verdict"]]
    except (VerificationError, OSError, ValueError) as exc:
        print(f"acv: {exc}", file=sys.stderr)
        return 3
