"""Real Bittensor chain client over the ``bittensor`` SDK (v11 API).

Read-only operations (metagraph, registration lookups, weight reads) work
with nothing but a reachable subtensor endpoint — no wallet needed. Write
operations (weight submission, registration) additionally need a loaded
Bittensor wallet (``~/.bittensor/wallets/<name>/hotkeys/<hotkey>``) with the
funded coldkey that owns the validator permit.

v11 mapping used here (verified against bittensor 11.3.8 on testnet):

    metagraph(netuid)     -> ``subtensor.neurons.all(netuid, lite=False)``:
                             hotkey, uid, stake, validator_permit and the
                             axon endpoint (``neuron.raw["axon_info"]``).
    registration(...)     -> the same neuron list, by hotkey.
    submit_weights(...)   -> the documented v11 intent pipeline:
                             ``bt.intents.build('set_weights', ...)`` then
                             ``sub.plan(intent, wallet)`` (fee + preflight,
                             nothing submitted) then ``sub.execute``. A
                             ``bt.Policy`` bounds max spend per transaction;
                             failures surface the SDK's semantic error code
                             and remediation hint instead of prose parsing.
    last_weight_submission(netuid)
                          -> ``subtensor.weights.weights(netuid)`` rows:
                             ``{validator_uid: {miner_uid: fraction}}``.

The SDK is imported lazily so this module is importable (and testable) on
machines where ``bittensor`` is not installed; calls then raise
:class:`BittensorChainError` instead of faking chain data. Nothing here
fabricates uids, stakes, blocks or transaction hashes.
"""

from __future__ import annotations

import os
import socket
import struct
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path
from typing import Any

from tracewarden_validator.chain.client import (
    ChallengeRotation,
    MetagraphSnapshot,
    MinerEndpoint,
    RegistrationInfo,
    WeightSubmission,
)

NETWORK_URLS = {
    "test": "wss://test.finney.opentensor.ai:443",
    "testnet": "wss://test.finney.opentensor.ai:443",
    "devnet": "wss://dev.chain.opentensor.ai:443",
    "finney": "wss://finney.opentensor.ai:443",
    "main": "wss://finney.opentensor.ai:443",
    "mainnet": "wss://finney.opentensor.ai:443",
    "local": "ws://127.0.0.1:9944",
}

U16_MAX = 65535


def _tao(value) -> float:
    """v11 returns stakes as Balance (subnet alpha on subnet neurons)."""
    for attr in ("alpha", "tao"):
        amount = getattr(value, attr, None)
        if amount is not None:
            try:
                return float(amount)
            except (TypeError, ValueError):
                continue
    return float(value)


class BittensorChainError(RuntimeError):
    """A chain operation failed or cannot run in this environment."""


class WalletUnavailable(BittensorChainError):
    """A write operation needs a loaded Bittensor wallet and none is configured."""


def _int_to_ip(value: int) -> str:
    return socket.inet_ntoa(struct.pack("!I", int(value)))


class BittensorChainClient:
    """ChainClient implementation backed by the bittensor v11 SDK."""

    def __init__(
        self,
        *,
        network: str = "test",
        wallet_name: str | None = None,
        wallet_hotkey: str | None = None,
        max_spend_tao: float | None = None,
    ) -> None:
        self.network = network
        url = NETWORK_URLS.get(network, network)
        if not url.startswith(("ws://", "wss://")):
            raise BittensorChainError(
                f"unknown network {network!r}; use one of {sorted(NETWORK_URLS)} or a ws(s):// URL"
            )
        self.chain_url = url
        self.wallet_name = wallet_name or os.environ.get("BT_WALLET_NAME", "default")
        self.wallet_hotkey = wallet_hotkey or os.environ.get("BT_WALLET_HOTKEY", "default")
        # Blast-radius bound for every mutation (bt.Policy at the client
        # choke point). Weight-setting fees are far below 1 TAO; override
        # deliberately, never casually.
        if max_spend_tao is None:
            max_spend_tao = float(os.environ.get("BT_MAX_SPEND_TAO", "1.0"))
        self.max_spend_tao = max_spend_tao

    # -- SDK plumbing ------------------------------------------------------

    def _require_sdk(self):
        try:
            import bittensor  # noqa: PLC0415 — lazy: optional heavy dependency
        except ImportError as exc:
            raise BittensorChainError(
                "the bittensor SDK is not installed; run `uv pip install bittensor` "
                "in the validator-runtime environment"
            ) from exc
        return bittensor

    @cached_property
    def _subtensor(self):
        bittensor = self._require_sdk()
        policy = bittensor.Policy(max_spend_tao=self.max_spend_tao, allow_raw_calls=False)
        return bittensor.Subtensor(network=self.chain_url, policy=policy)

    def own_hotkey_ss58(self) -> str:
        """This validator's own hotkey address (auth identity for dispatch)."""
        return str(self._wallet().hotkey.ss58_address)

    def _wallet(self):
        hotkey_file = (
            Path.home() / ".bittensor" / "wallets" / self.wallet_name / "hotkeys" / self.wallet_hotkey
        )
        if not hotkey_file.exists():
            raise WalletUnavailable(
                f"no Bittensor wallet hotkey at {hotkey_file}; create one with "
                f"`btcli wallet new_hotkey --wallet {self.wallet_name} "
                f"--wallet-hotkey {self.wallet_hotkey}` (and fund the coldkey) before "
                f"submitting weights to {self.chain_url}"
            )
        self._require_sdk()
        from bittensor.wallet import Wallet  # noqa: PLC0415 — lazy, documented v11 surface

        return Wallet(name=self.wallet_name, hotkey=self.wallet_hotkey)

    def _neurons(self, netuid: int):
        """Full (non-lite) neuron records: hotkey, uid, stake, permit, axon."""
        try:
            return self._subtensor.neurons.all(netuid=netuid, lite=False)
        except Exception as exc:  # noqa: BLE001 — SDK/network errors surface as chain errors
            raise BittensorChainError(f"failed to read neurons from {self.chain_url}: {exc}") from exc

    def _current_block(self) -> int:
        try:
            return int(self._subtensor.block)
        except Exception as exc:  # noqa: BLE001
            raise BittensorChainError(f"failed to read current block: {exc}") from exc

    @staticmethod
    def _endpoint_from_neuron(neuron) -> str:
        raw = getattr(neuron, "raw", None) or {}
        axon = raw.get("axon_info") or {}
        ip, port = int(axon.get("ip") or 0), int(axon.get("port") or 0)
        if ip and port:
            return f"http://{_int_to_ip(ip)}:{port}"
        return ""

    # -- ChainClient -------------------------------------------------------

    def metagraph(self, netuid: int) -> MetagraphSnapshot:
        neurons = self._neurons(netuid)
        miners = []
        validator_hotkeys = []
        for neuron in neurons:
            # Validators hold permits and run this software, not challenges:
            # dispatching to them would score the validator fleet against itself.
            if getattr(neuron, "validator_permit", False):
                validator_hotkeys.append(str(neuron.hotkey))
                continue
            stake = _tao(getattr(neuron, "total_stake", 0.0) or 0.0)
            base_url = self._endpoint_from_neuron(neuron)
            if base_url:
                miners.append(
                    MinerEndpoint(
                        hotkey=str(neuron.hotkey),
                        uid=int(neuron.uid),
                        base_url=base_url,
                        stake=stake,
                    )
                )
        return MetagraphSnapshot(
            netuid=netuid,
            block=self._current_block(),
            captured_at=datetime.now(UTC),
            miners=tuple(sorted(miners, key=lambda e: e.uid)),
            validator_hotkeys=tuple(validator_hotkeys),
        )

    def registration(self, hotkey: str, netuid: int) -> RegistrationInfo:
        for neuron in self._neurons(netuid):
            if str(neuron.hotkey) == hotkey:
                return RegistrationInfo(
                    hotkey=hotkey,
                    registered=True,
                    uid=int(neuron.uid),
                    stake=_tao(getattr(neuron, "total_stake", 0.0) or 0.0),
                )
        return RegistrationInfo(hotkey=hotkey, registered=False)

    def register(self, hotkey: str, netuid: int, endpoint_url: str) -> RegistrationInfo:
        """Register the loaded wallet's hotkey into the subnet.

        The endpoint URL is advertised by the miner's own axon when it serves;
        this client verifies the resulting registration instead of claiming it.
        """
        del hotkey, endpoint_url  # the registered hotkey is the wallet's own
        wallet = self._wallet()
        sub = self._subtensor
        register_fn = getattr(sub, "register_wallet", None)
        if register_fn is None:
            raise BittensorChainError(
                "installed bittensor SDK lacks register_wallet; register with "
                "`btcli subnet register` against " + self.chain_url
            )
        try:
            result = register_wallet(register_fn, wallet)
        except TypeError as exc:
            raise BittensorChainError(
                f"register_wallet signature mismatch for this SDK build ({exc}); "
                f"register with `btcli subnet register` against {self.chain_url} "
                "and verify with BittensorChainClient.registration()"
            ) from exc
        if not getattr(result, "success", True):
            raise BittensorChainError(
                f"registration rejected: {getattr(result, 'message', result)}"
            )
        return self.registration(wallet.hotkey.ss58_address, netuid)

    def submit_weights(self, netuid: int, weights: dict[str, int]) -> WeightSubmission:
        """Submit hotkey -> u16 weights via the SDK's high-level set_weights.

        The chain stores row-normalized u16 values, so the SDK rescales the
        provided u16 weights to fractions and re-quantizes; what lands on
        chain preserves the proportions, not the absolute magnitudes.
        """
        if not weights:
            raise ValueError("weights must not be empty")
        self._wallet()  # refuse early, with instructions, if no wallet exists
        uid_by_hotkey = {
            str(neuron.hotkey): int(neuron.uid) for neuron in self._neurons(netuid)
        }
        unknown = set(weights) - set(uid_by_hotkey)
        if unknown:
            raise ValueError(
                f"weights reference hotkeys not registered on {self.chain_url} netuid {netuid}: "
                f"{sorted(unknown)}"
            )
        fractions = {
            uid_by_hotkey[hk]: min(1.0, int(w) / U16_MAX) for hk, w in weights.items()
        }
        bittensor = self._require_sdk()
        # Documented v11 pipeline: build the intent, plan it (fee estimate +
        # registration/rate-limit preflight, nothing submitted), then execute
        # under the client's bt.Policy spend cap. Preflight and execution
        # failures raise ChainError with a semantic code and remediation hint.
        intent = bittensor.intents.build(
            "set_weights", {"netuid": netuid, "weights": fractions}
        )
        try:
            wallet = self._wallet()
            plan = self._subtensor.plan(intent, wallet)
            if not getattr(plan, "ok", True):
                error = getattr(plan, "error", None)
                raise BittensorChainError(
                    "set_weights plan rejected by policy/preflight: "
                    f"{getattr(error, 'code', 'unknown')} — {getattr(error, 'remediation', plan)}"
                )
            result = self._subtensor.execute(intent, wallet)
        except BittensorChainError:
            raise
        except Exception as exc:  # noqa: BLE001 — SDK ChainError and transport errors
            raise BittensorChainError(f"set_weights failed: {exc}") from exc
        if not getattr(result, "success", True):
            error = getattr(result, "error", None)
            raise BittensorChainError(
                "set_weights rejected by chain: "
                f"{getattr(error, 'code', 'unknown')} — "
                f"{getattr(error, 'remediation', None) or getattr(error, 'message', result)}"
            )
        tx_hash = (
            getattr(result, "extrinsic_hash", None)
            or getattr(result, "extrinsic_id", None)
            or getattr(result, "hash", None)
        )
        return WeightSubmission(
            netuid=netuid,
            weights=dict(weights),
            submitted_at=datetime.now(UTC),
            block=self._current_block(),
            tx_hash=tx_hash,
        )

    def last_weight_submission(self, netuid: int) -> WeightSubmission | None:
        """Our validator's on-chain weight row, mapped back to hotkeys.

        The chain row-normalizes to fractions; the u16 values returned here
        are those fractions scaled back by 65535, i.e. the proportions that
        are actually on chain. With commit-reveal enabled the row stays
        hidden until the chain reveals the timelocked commit, so a fresh
        submission can legitimately read back as None for one reveal period.
        """
        rows = self._subtensor.weights.weights(netuid)
        neurons = self._neurons(netuid)
        hotkey_by_uid = {int(neuron.uid): str(neuron.hotkey) for neuron in neurons}
        # wallet_hotkey is the local hotkey *name*; the chain keys rows by
        # ss58, so resolve the loaded wallet's hotkey address.
        try:
            our_hotkey = str(self._wallet().hotkey.ss58_address)
        except Exception as exc:  # noqa: BLE001 — no wallet files: nothing to read
            raise WalletUnavailable(
                "cannot resolve the wallet hotkey; load the wallet first"
            ) from exc
        our_uid = next(
            (int(n.uid) for n in neurons if str(n.hotkey) == our_hotkey), None
        )
        if our_uid is None or our_uid not in rows:
            return None
        row = rows[our_uid]
        if isinstance(row, dict):
            pairs: list[tuple[Any, Any]] = list(row.items())
            u16 = False
        else:
            pairs = [(dest, value) for dest, value in row]
            u16 = True
        weights = {
            hotkey_by_uid[dest]: round(float(value) * (1 if u16 else U16_MAX))
            for dest, value in pairs
            if dest in hotkey_by_uid and value
        }
        if not weights:
            return None
        our_neuron = next(
            (n for n in neurons if str(n.hotkey) == our_hotkey), None
        )
        block: int | None = None
        for attr in ("last_update", "weights_last_updated", "last_update_block"):
            raw = getattr(our_neuron, attr, None) if our_neuron is not None else None
            if raw is not None:
                try:
                    block = int(raw)
                except (TypeError, ValueError):
                    block = None
                if block is not None:
                    break
        return WeightSubmission(
            netuid=netuid,
            weights=weights,
            submitted_at=datetime.now(UTC),
            block=block,
        )

    def challenge_rotation(self, netuid: int) -> ChallengeRotation:
        # Vanilla Bittensor subnets have no TRACEWARDEN storage pallet to hold
        # an operator-managed rotation id, so derive it from chain height:
        # each round issued at a new block is a fresh rotation, preserving
        # the anti-duplication property (a miner cannot have analyzed a
        # challenge from a rotation it never received). Deploying the
        # TRACEWARDEN pallet would let the benchmark foundry pin rotations
        # explicitly instead.
        return ChallengeRotation(rotation_id=f"block-{self._current_block()}")


def register_wallet(register_fn, wallet):
    """Call the SDK's register_wallet with the wallet as its own payer."""
    return register_fn(wallet=wallet, payer=wallet)
