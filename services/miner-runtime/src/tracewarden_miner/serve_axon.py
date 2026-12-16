"""Publish this miner's axon endpoint on-chain (Bittensor v11 ServeAxon).

Uses the documented v11 intent pipeline, copied from the validator's
``BittensorChainClient.submit_weights``::

    bt.intents.build('serve_axon', {...}) -> sub.plan -> sub.execute

under ``bt.Policy(max_spend_tao)``. The miner otherwise stays chain-free:
this module is the only place the miner talks to the chain, used by
operator tooling (``scripts/subnet/serve_miner.sh``), never by the HTTP
challenge path.

Dry-run by default: builds the intent and runs ``plan`` (fee + preflight,
submits nothing). ``--apply`` additionally requires typed confirmation
(``SERVE MINER <network> <netuid>``) on non-local networks before
``execute``. SDK/wallet failures surface verbatim; nothing is faked.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

NETWORK_URLS = {
    "test": "wss://test.finney.opentensor.ai:443",
    "testnet": "wss://test.finney.opentensor.ai:443",
    "devnet": "wss://dev.chain.opentensor.ai:443",
    "finney": "wss://finney.opentensor.ai:443",
    "main": "wss://finney.opentensor.ai:443",
    "mainnet": "wss://finney.opentensor.ai:443",
    "local": "ws://127.0.0.1:9944",
}


class ServeAxonError(RuntimeError):
    """ServeAxon publication failed or cannot run here."""


@dataclass(frozen=True)
class ServeResult:
    applied: bool
    plan_ok: bool
    tx_hash: str | None
    intent_params: dict[str, Any]


def _require_sdk():
    try:
        import bittensor  # noqa: PLC0415 — lazy optional dependency (axon extra)
    except ImportError as exc:
        raise ServeAxonError(
            "the bittensor SDK is not installed; install the miner's axon extra "
            "(`uv sync --extra axon` in services/miner-runtime)"
        ) from exc
    return bittensor


def _wallet(bittensor, wallet_name: str, wallet_hotkey: str):
    hotkey_file = Path.home() / ".bittensor" / "wallets" / wallet_name / "hotkeys" / wallet_hotkey
    if not hotkey_file.exists():
        raise ServeAxonError(
            f"no Bittensor wallet hotkey at {hotkey_file}; create one with "
            f"`btcli wallet new_hotkey --wallet {wallet_name} --wallet-hotkey {wallet_hotkey}` "
            "before publishing an axon"
        )
    from bittensor.wallet import Wallet  # noqa: PLC0415 — documented v11 surface

    return Wallet(name=wallet_name, hotkey=wallet_hotkey)


def serve_axon(
    *,
    network: str,
    netuid: int,
    ip: str,
    port: int,
    protocol: int = 1,
    apply: bool = False,
    wallet_name: str | None = None,
    wallet_hotkey: str | None = None,
    max_spend_tao: float | None = None,
    _bittensor: Any = None,
    _subtensor: Any = None,
    _wallet_obj: Any = None,
) -> ServeResult:
    """Plan (and optionally execute) a ServeAxon intent for this hotkey.

    ``apply=False`` stops after ``plan`` and reports ``applied=False``.
    """
    if not (1 <= port <= 65535):
        raise ValueError("port must be in 1..65535")
    url = NETWORK_URLS.get(network, network)
    if not url.startswith(("ws://", "wss://")):
        raise ServeAxonError(f"unknown network {network!r}; use one of {sorted(NETWORK_URLS)}")
    bittensor = _bittensor or _require_sdk()
    wallet_name = wallet_name or os.environ.get("BT_WALLET_NAME", "default")
    wallet_hotkey = wallet_hotkey or os.environ.get("BT_WALLET_HOTKEY", "default")
    if max_spend_tao is None:
        max_spend_tao = float(os.environ.get("BT_MAX_SPEND_TAO", "1.0"))
    wallet = _wallet_obj or _wallet(bittensor, wallet_name, wallet_hotkey)
    if _subtensor is None:
        policy = bittensor.Policy(max_spend_tao=max_spend_tao, allow_raw_calls=False)
        subtensor = bittensor.Subtensor(network=url, policy=policy)
    else:
        subtensor = _subtensor
    params: dict[str, Any] = {"netuid": netuid, "ip": ip, "port": port, "protocol": protocol}
    try:
        intent = bittensor.intents.build("serve_axon", params)
    except Exception as exc:  # noqa: BLE001 — surface SDK intent errors verbatim
        raise ServeAxonError(f"serve_axon intent build failed: {exc}") from exc
    try:
        plan = subtensor.plan(intent, wallet)
        if not getattr(plan, "ok", True):
            error = getattr(plan, "error", None)
            raise ServeAxonError(
                "serve_axon plan rejected by policy/preflight: "
                f"{getattr(error, 'code', 'unknown')} — {getattr(error, 'remediation', plan)}"
            )
        if not apply:
            return ServeResult(applied=False, plan_ok=True, tx_hash=None, intent_params=params)
        result = subtensor.execute(intent, wallet)
    except ServeAxonError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ServeAxonError(f"serve_axon failed: {exc}") from exc
    if not getattr(result, "success", True):
        error = getattr(result, "error", None)
        raise ServeAxonError(
            "serve_axon rejected by chain: "
            f"{getattr(error, 'code', 'unknown')} — "
            f"{getattr(error, 'remediation', None) or getattr(error, 'message', result)}"
        )
    tx_hash = (
        getattr(result, "extrinsic_hash", None)
        or getattr(result, "extrinsic_id", None)
        or getattr(result, "hash", None)
    )
    return ServeResult(applied=True, plan_ok=True, tx_hash=tx_hash, intent_params=params)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tracewarden-serve-axon")
    parser.add_argument("--network", default=os.environ.get("TRACEWARDEN_NETWORK", "devnet"))
    parser.add_argument("--netuid", type=int, default=int(os.environ.get("TRACEWARDEN_NETUID", "3")))
    parser.add_argument(
        "--ip",
        default=os.environ.get("TRACEWARDEN_MINER_PUBLIC_IP", ""),
        help="public IP to publish (env TRACEWARDEN_MINER_PUBLIC_IP)",
    )
    parser.add_argument("--port", type=int, default=int(os.environ.get("TW_MINER_PORT", "9100")))
    parser.add_argument("--protocol", type=int, default=1)
    parser.add_argument("--apply", action="store_true", help="execute after planning (default: plan only)")
    args = parser.parse_args(argv)
    if not args.ip:
        print("error: --ip / TRACEWARDEN_MINER_PUBLIC_IP is required", file=sys.stderr)
        return 2
    if args.apply and args.network.strip().lower() != "local":
        expected = f"SERVE MINER {args.network.strip()} {args.netuid}"
        try:
            supplied = input(f"Type '{expected}' to confirm axon publication: ")
        except EOFError:
            supplied = ""
        if supplied != expected:
            print("axon publication cancelled; nothing was submitted", file=sys.stderr)
            return 2
    try:
        result = serve_axon(
            network=args.network,
            netuid=args.netuid,
            ip=args.ip,
            port=args.port,
            protocol=args.protocol,
            apply=args.apply,
        )
    except (ServeAxonError, ValueError) as exc:
        print(f"serve_axon refused: {exc}", file=sys.stderr)
        return 1
    mode = "applied" if result.applied else "plan-only (dry run)"
    print(f"{mode}: netuid={args.netuid} ip={args.ip} port={args.port} tx={result.tx_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
