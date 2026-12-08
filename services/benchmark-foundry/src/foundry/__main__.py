"""CLI: python -m foundry generate --scenario prompt_injection --count 20 --seed 42 --out benchmarks/scenarios"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from foundry.generator import DEFAULT_SPLIT_RATIOS, generate_dataset
from foundry.scenarios import SCENARIOS, get_scenario
from foundry.writer import write_dataset


def _generate(args: argparse.Namespace) -> int:
    try:
        spec = get_scenario(args.scenario)
    except KeyError as exc:
        print(exc.args[0], file=sys.stderr)
        return 2
    ratios = tuple(args.split_ratio) if args.split_ratio else DEFAULT_SPLIT_RATIOS
    now = datetime.fromtimestamp(args.generated_at, tz=timezone.utc) if args.generated_at is not None else None
    cases, manifest = generate_dataset(spec, args.count, args.seed, split_ratios=ratios, now=now)  # type: ignore[arg-type]
    directory = write_dataset(cases, manifest, Path(args.out))
    print(
        f"{spec.scenario_id}: {manifest.count} cases "
        f"(train={manifest.counts.train} validation={manifest.counts.validation} "
        f"hidden_test={manifest.counts.hidden_test}) -> {directory}"
    )
    return 0


def _list(_args: argparse.Namespace) -> int:
    for scenario_id, spec in SCENARIOS.items():
        kind = "malicious" if spec.malicious else "benign "
        print(f"{scenario_id:32s} {kind} {spec.description}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="foundry", description="TRACEWARDEN benchmark scenario foundry")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="generate a benchmark dataset")
    gen.add_argument("--scenario", required=True, help="scenario id (see `foundry list`)")
    gen.add_argument("--count", type=int, default=20)
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--out", type=Path, default=Path("benchmarks/scenarios"))
    gen.add_argument("--split-ratio", nargs=3, type=float, metavar=("TRAIN", "VAL", "HIDDEN"))
    gen.add_argument("--generated-at", type=float, default=None, help="unix timestamp for reproducible manifests")
    gen.set_defaults(func=_generate)

    lst = sub.add_parser("list", help="list available scenarios")
    lst.set_defaults(func=_list)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
