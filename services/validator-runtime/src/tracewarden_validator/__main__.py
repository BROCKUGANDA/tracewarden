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
import os
import sys
from pathlib import Path

from tracewarden_core.models import Trace

from tracewarden_validator.challenge import BenchmarkCase, GroundTruth
from tracewarden_validator.chain import (
    BittensorChainClient,
    BittensorChainError,
    ChainClient,
    LocalChainClient,
    WalletUnavailable,
)
from tracewarden_validator.config import ValidatorConfig
from tracewarden_validator.dispatch import ChallengeDispatcher
from tracewarden_validator.records import RecordStore
from tracewarden_validator.runtime import ValidatorRuntime


def _env_int(name: str, default: int | None) -> int | None:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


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


def load_miners(path: Path, netuid: int) -> tuple[LocalChainClient, dict[str, bytes]]:
    chain = LocalChainClient()
    secrets: dict[str, bytes] = {}
    for row in json.loads(path.read_text(encoding="utf-8")):
        chain.register(row["hotkey"], netuid, row["base_url"])
        secrets[row["hotkey"]] = bytes.fromhex(row["secret_hex"])
    return chain, secrets


def load_secrets(path: Path) -> dict[str, bytes]:
    """Secrets for dispatch only: on a real chain the miners come from the metagraph."""
    rows = json.loads(path.read_text(encoding="utf-8"))
    return {row["hotkey"]: bytes.fromhex(row["secret_hex"]) for row in rows}


def _make_http_auth_signer():
    """Build a Bittensor HTTP-auth signer when a validator wallet is configured."""
    wallet_name = (
        os.environ.get("TRACEWARDEN_WALLET_NAME") or os.environ.get("BT_WALLET_NAME", "")
    ).strip()
    hotkey_name = (
        os.environ.get("TRACEWARDEN_HOTKEY_NAME") or os.environ.get("BT_WALLET_HOTKEY", "")
    ).strip()
    if not wallet_name or not hotkey_name:
        return None

    import bittensor as bt

    cache: dict[str, object] = {}

    def _sign(*, method: str, path: str, body: bytes, receiver_ss58: str) -> dict[str, str]:
        if "wallet" not in cache:
            cache["wallet"] = bt.Wallet(name=wallet_name, hotkey=hotkey_name)
        return bt.http_auth.sign(
            cache["wallet"], method=method, path=path, body=body, receiver_ss58=receiver_ss58
        )

    return _sign


def _print_chain_status(network: str, netuid: int) -> int:
    chain = BittensorChainClient(
        network=network,
        wallet_name=os.environ.get("TRACEWARDEN_WALLET_NAME") or os.environ.get("BT_WALLET_NAME"),
        wallet_hotkey=os.environ.get("TRACEWARDEN_HOTKEY_NAME") or os.environ.get("BT_WALLET_HOTKEY"),
    )
    try:
        snapshot = chain.metagraph(netuid)
    except BittensorChainError:
        print(
            json.dumps(
                {"status": "unavailable", "network": network, "netuid": netuid},
                indent=2,
                sort_keys=True,
            )
        )
        return 1

    own_hotkey = None
    try:
        own_hotkey = chain.own_hotkey_ss58()
    except WalletUnavailable:
        pass

    registration = {"state": "not_checked"}
    weights = {"state": "not_checked"}
    if own_hotkey:
        info = chain.registration(own_hotkey, netuid)
        registration = {
            "registered": info.registered,
            "state": "registered" if info.registered else "not_registered",
            "uid": info.uid,
            "stake": info.stake,
        }
        try:
            submission = chain.last_weight_submission(netuid)
        except WalletUnavailable:
            weights = {"state": "wallet_unavailable"}
        else:
            weights = (
                {
                    "state": "visible",
                    "block": submission.block,
                    "by_hotkey": submission.weights,
                }
                if submission is not None
                else {"state": "not_visible_or_commit_reveal_pending"}
            )

    print(
        json.dumps(
            {
                "status": "ok",
                "network": network,
                "netuid": netuid,
                "block": snapshot.block,
                "observed_at": snapshot.captured_at.isoformat(),
                "metagraph": {
                    "registered_nodes": len(snapshot.miners) + len(snapshot.validator_hotkeys),
                    "miners": len(snapshot.miners),
                    "validators": len(snapshot.validator_hotkeys),
                },
                "registration": registration,
                "weights": weights,
                "emissions": {"state": "not_supported_by_current_adapter"},
                "alpha_market": {"state": "not_supported_by_current_adapter"},
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tracewarden-validator")
    parser.add_argument("--status", action="store_true", help="read-only subnet status as JSON")
    parser.add_argument("--benchmark", type=Path, help="JSONL benchmark cases")
    parser.add_argument("--miners", type=Path, help="miner endpoints + secrets")
    parser.add_argument("--records", type=Path, default=Path(".tracewarden/records"))
    parser.add_argument(
        "--netuid",
        type=int,
        default=_env_int("TRACEWARDEN_NETUID", None),
        help="subnet netuid (env TRACEWARDEN_NETUID)",
    )
    parser.add_argument(
        "--network",
        default=os.environ.get("TRACEWARDEN_NETWORK", "local"),
        help=(
            "local (default, in-process chain) or a Bittensor network: "
            "mainnet/finney, testnet, devnet, or a ws(s):// endpoint "
            "(env TRACEWARDEN_NETWORK)"
        ),
    )
    submit_group = parser.add_mutually_exclusive_group()
    submit_group.add_argument(
        "--submit",
        action="store_true",
        help="submit the evaluated weights (non-local networks require typed confirmation)",
    )
    submit_group.add_argument(
        "--no-submit", action="store_true", help="evaluate only, do not submit weights"
    )
    args = parser.parse_args(argv)
    if args.status:
        if args.network.strip().casefold() == "local":
            parser.error("--status requires an explicit non-local --network")
        if args.netuid is None or args.netuid < 1:
            parser.error("--status requires a positive --netuid")
        return _print_chain_status(args.network, args.netuid)
    if args.benchmark is None or args.miners is None:
        parser.error("--benchmark and --miners are required unless --status is used")
    if args.network.strip().lower() != "local" and args.netuid is None:
        parser.error(
            "--netuid / TRACEWARDEN_NETUID is required for non-local networks "
            "(refusing to default to netuid 1, the root subnet)"
        )

    cases = load_cases(args.benchmark)
    if not cases:
        print("no benchmark cases", file=sys.stderr)
        return 2
    chain: ChainClient
    if args.network.strip().lower() == "local":
        chain, secrets = load_miners(args.miners, args.netuid or 1)
    else:
        chain = BittensorChainClient(
            network=args.network,
            wallet_name=os.environ.get("TRACEWARDEN_WALLET_NAME") or None,
            wallet_hotkey=os.environ.get("TRACEWARDEN_HOTKEY_NAME") or None,
        )
        secrets = load_secrets(args.miners)
        # The dispatch secrets are keyed by miner hotkey; a metagraph miner
        # nobody can authenticate to is simply skipped by the runtime, so
        # surface the mismatch instead of running a round that reaches no one.
        reachable = {m.hotkey for m in chain.metagraph(args.netuid).miners}
        unmatched = sorted(reachable - secrets.keys())
        if unmatched:
            print(
                f"warning: {len(unmatched)} metagraph miner(s) have no secret in "
                f"{args.miners}: {', '.join(unmatched[:5])}{' ...' if len(unmatched) > 5 else ''}",
                file=sys.stderr,
            )
    print(f"chain={args.network} netuid={args.netuid}")
    own_hotkey = getattr(chain, "own_hotkey_ss58", None)
    validator_identity = own_hotkey() if callable(own_hotkey) else "validator-local"
    vcfg = ValidatorConfig(netuid=args.netuid or 1, validator_hotkey=validator_identity)
    runtime = ValidatorRuntime(
        config=vcfg,
        chain=chain,
        dispatcher=ChallengeDispatcher(
            max_concurrency=vcfg.max_concurrency,
            timeout_s=vcfg.per_miner_timeout_s,
            signer_hotkey=validator_identity,
            http_auth_signer=_make_http_auth_signer(),
        ),
        secrets=secrets,
        store=RecordStore(args.records),
    )

    async def _run():
        rounds = [await runtime.run_round(case) for case in cases]
        aggregates = runtime.aggregate(rounds)
        return rounds, aggregates

    rounds, aggregates = asyncio.run(_run())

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
    record = None
    if args.submit and not args.no_submit:
        if args.network.strip().lower() != "local":
            expected = f"SUBMIT WEIGHTS {args.network.strip()} {args.netuid}"
            try:
                supplied = input(f"Type '{expected}' to confirm: ")
            except EOFError:
                supplied = ""
            if supplied != expected:
                print("weight submission cancelled; no weights were submitted", file=sys.stderr)
                return 2
        record = runtime.submit_weights(aggregates)
    if record is not None:
        print(f"weights submitted at block {record.block} ({len(record.weights)} miners)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
