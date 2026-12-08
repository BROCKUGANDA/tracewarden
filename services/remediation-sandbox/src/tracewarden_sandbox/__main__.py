"""CLI: replay a remediation plan against a trace JSON file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tracewarden_core.models import Trace

from tracewarden_sandbox.policies import PolicyLibrary
from tracewarden_sandbox.replay.engine import RemediationPlan, ReplayEngine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tracewarden-sandbox", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    replay = sub.add_parser("replay", help="replay a plan against a trace")
    replay.add_argument("--trace", required=True, type=Path)
    replay.add_argument("--plan", required=True, type=Path)
    replay.add_argument("--pretty", action="store_true")
    sub.add_parser("policies", help="list the policy library")

    args = parser.parse_args(argv)
    library = PolicyLibrary.load()
    if args.command == "policies":
        for key in sorted(getattr(library, "_policies", {})):
            policy = library.get(*key.split("@", 1))
            print(f"{key:<32} rules={len(policy.rules):<3} {policy.description}")
        return 0

    trace = Trace.model_validate(json.loads(args.trace.read_text(encoding="utf-8")))
    plan = RemediationPlan.model_validate(json.loads(args.plan.read_text(encoding="utf-8")))
    result = ReplayEngine(library).replay(trace, plan)
    print(result.model_dump_json(indent=2 if args.pretty else None))
    return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main())
