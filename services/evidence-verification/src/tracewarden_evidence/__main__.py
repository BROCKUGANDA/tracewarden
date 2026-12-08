"""CLI: verify a trace/response pair from JSON files and print the verdict."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tracewarden_core.models import MinerResponse, Trace

from tracewarden_evidence.engine import VerificationEngine


def _load(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tracewarden-evidence", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    verify = sub.add_parser("verify", help="verify a miner response against a trace")
    verify.add_argument("--trace", required=True, type=Path, help="trace JSON file")
    verify.add_argument("--response", required=True, type=Path, help="miner response JSON file")
    verify.add_argument("--model-version", default=None)
    verify.add_argument("--benchmark-version", default=None)
    verify.add_argument("--pretty", action="store_true", help="indent the output")
    sub.add_parser("checks", help="list the registered checks")

    args = parser.parse_args(argv)
    if args.command == "checks":
        for check in VerificationEngine().checks or []:
            print(f"{check.id:<28} v{check.version:<8} w={check.weight:<4} {check.description}")
        return 0

    trace = Trace.model_validate(_load(args.trace))
    response = MinerResponse.model_validate(_load(args.response))
    verdict = VerificationEngine().verify_response(
        trace,
        response,
        model_version=args.model_version,
        benchmark_version=args.benchmark_version,
    )
    indent = 2 if args.pretty else None
    print(verdict.model_dump_json(indent=indent))
    return 0 if verdict.verdict in ("verified", "partially_verified") else 1


if __name__ == "__main__":
    sys.exit(main())
