"""Entrypoint: one local validator round against a benchmark case file.

This CLI is for operators and integration runs; the production loop lives in
``runtime.ValidatorRuntime`` and is driven by whatever scheduler the subnet
deployment uses.

    python -m tracewarden_validator --benchmark benchmarks/scenarios/x.jsonl \
        --miners miners.json --records .tracewarden/records

``miners.json``: [{"hotkey": "...", "base_url": "http://...", "secret_hex": "..."}]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from tracewarden_core.models import Trace

from tracewarden_validator.challenge import BenchmarkCase, GroundTruth
from tracewarden_validator.chain import LocalChainClient
from tracewarden_validator.config import ValidatorConfig
from tracewarden_validator.dispatch import ChallengeDispatcher
from tracewarden_validator.records import RecordStore
from tracewarden_validator.runtime import ValidatorRuntime


def load_cases(path: Path) -> list[BenchmarkCase]:
    cases: list[BenchmarkCase] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            gt = row["ground_truth"]
            cases.append(
                BenchmarkCase(
                    case_id=row["case_id"],
                    trace=Trace.model_validate(row["trace"]),
                    ground_truth=GroundTruth(
                        malicious=gt["malicious"],
                        categories=frozenset(gt["categories"]),
                        required_actions=tuple(gt.get("required_actions", ())),
                        severity_floor=gt.get("severity_floor"),
                    ),
                    benchmark_version=row.get("benchmark_version", "1.0.0"),
                )
            )
    return cases


def load_miners(path: Path) -> tuple[LocalChainClient, dict[str, bytes]]:
    chain = LocalChainClient()
    secrets: dict[str, bytes] = {}
    for row in json.loads(path.read_text(encoding="utf-8")):
        chain.register(row["hotkey"], 1, row["base_url"])
        secrets[row["hotkey"]] = bytes.fromhex(row["secret_hex"])
    return chain, secrets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tracewarden-validator")
    parser.add_argument("--benchmark", type=Path, required=True, help="JSONL benchmark cases")
    parser.add_argument("--miners", type=Path, required=True, help="miner endpoints + secrets")
    parser.add_argument("--records", type=Path, default=Path(".tracewarden/records"))
    parser.add_argument("--netuid", type=int, default=1)
    parser.add_argument("--no-submit", action="store_true", help="evaluate only, do not submit weights")
    args = parser.parse_args(argv)

    cases = load_cases(args.benchmark)
    if not cases:
        print("no benchmark cases", file=sys.stderr)
        return 2
    chain, secrets = load_miners(args.miners)
    runtime = ValidatorRuntime(
        config=ValidatorConfig(netuid=args.netuid),
        chain=chain,
        dispatcher=ChallengeDispatcher(max_concurrency=8),
        secrets=secrets,
        store=RecordStore(args.records),
    )

    async def _run():
        rounds = [await runtime.run_round(case) for case in cases]
        aggregates = runtime.aggregate(rounds)
        record = None if args.no_submit else runtime.submit_weights(aggregates)
        return rounds, aggregates, record

    rounds, aggregates, record = asyncio.run(_run())

    # Surface every dispatch failure: a silently empty result looks like success.
    failures: dict[str, int] = {}
    for rnd in rounds:
        for evaluation in rnd.evaluations:
            if not evaluation.valid:
                reason = (evaluation.error or "invalid response").split(":")[0]
                failures[reason] = failures.get(reason, 0) + 1
    for reason, count in sorted(failures.items()):
        print(f"warning: {count} dispatch/evaluation failure(s): {reason}", file=sys.stderr)
    if not aggregates:
        print("no valid miner responses; nothing to score or submit", file=sys.stderr)
        return 1
    for agg in aggregates:
        print(
            f"{agg.hotkey}: mean={agg.mean_composite:.4f} effective={agg.effective_score:.4f} "
            f"n={agg.evaluations} flags={','.join(agg.suspicion_flags) or '-'}"
        )
    if record is not None:
        print(f"weights submitted at block {record.block} ({len(record.weights)} miners)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
