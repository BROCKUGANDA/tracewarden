"""Gamma service-payment adapter over the bittensor SDK (v11 reads + intents).

Gamma is Bittensor's dollar-valued service-credit rail: a subnet service lists
itself with ``set_service``, and customers spend gamma at that service's
hotkey. For TRACEWARDEN this is the on-subnet commercial rail alongside the
web payment providers: the on-chain ``gamma_spent`` row is the usage-metering
input for what a customer hotkey consumed at our service.

Verified against bittensor 11.3.8 on testnet:

    deposit(netuid, hotkey)   -> ``read('gamma_deposit', ...)``: None when no
                                 deposit exists at the hotkey.
    spent_by(...)             -> ``read('gamma_spent', ...)``: gamma units a
                                 customer hotkey has spent at a service.
    mint_quote(...)           -> ``read('quote_mint_gamma', ...)``: raises
                                 :class:`GammaDisabled` while the chain has
                                 gamma minting disabled (currently true on
                                 testnet netuid 1).
    service_listing(...)      -> ``read('services', netuid)``: registered
                                 service URLs per hotkey.
    set_service(...)          -> the documented intent pipeline (build → plan
                                 → execute) under the client's ``bt.Policy``
                                 spend cap; refuses loudly without a funded,
                                 registered wallet - never fakes a listing.

Gamma amounts here are raw on-chain gamma units (10^9 units per US dollar);
values are returned exactly as the chain reports them, never rescaled.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path

from tracewarden_validator.chain.bittensor_client import (
    NETWORK_URLS,
    BittensorChainError,
    WalletUnavailable,
)

#: On-chain gamma units per US dollar (per the Gamma precompile spec).
GAMMA_UNITS_PER_USD = 1_000_000_000


class GammaChainError(BittensorChainError):
    """A gamma read or write failed on chain."""


class GammaDisabled(GammaChainError):
    """Gamma minting (or gamma itself) is disabled network-wide or on the subnet."""


@dataclass(frozen=True)
class GammaDeposit:
    """A gamma deposit held at a hotkey, as the chain reports it."""

    netuid: int
    hotkey: str
    coldkey: str
    balance_gamma: float
    daily_spend_cap_gamma: float | None  # None = uncapped
    spendable_gamma: float
    read_at: datetime


@dataclass(frozen=True)
class MintQuote:
    """What minting ``amount_tao`` would give right now, per the chain."""

    netuid: int
    amount_tao: float
    alpha: float
    value_usd: float
    gamma_units: float


class GammaServiceClient:
    """Read gamma state and list/update TRACEWARDEN's on-chain service."""

    def __init__(
        self,
        *,
        network: str = "test",
        service_hotkey: str | None = None,
        wallet_name: str | None = None,
        wallet_hotkey: str | None = None,
        max_spend_tao: float | None = None,
    ) -> None:
        url = NETWORK_URLS.get(network, network)
        if not url.startswith(("ws://", "wss://")):
            raise BittensorChainError(
                f"unknown network {network!r}; use one of {sorted(NETWORK_URLS)} or a ws(s):// URL"
            )
        self.network = network
        self.chain_url = url
        self.service_hotkey = service_hotkey  # None = the wallet's own hotkey
        self.wallet_name = wallet_name or os.environ.get("BT_WALLET_NAME", "default")
        self.wallet_hotkey = wallet_hotkey or os.environ.get("BT_WALLET_HOTKEY", "default")
        if max_spend_tao is None:
            max_spend_tao = float(os.environ.get("BT_MAX_SPEND_TAO", "1.0"))
        self.max_spend_tao = max_spend_tao

    # -- SDK plumbing (same shape as BittensorChainClient) ------------------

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

    def _read(self, name: str, **params):
        try:
            return self._subtensor.read(name, **params)
        except GammaDisabled:
            raise
        except Exception as exc:  # noqa: BLE001 — SDK/network errors surface as chain errors
            raise GammaChainError(f"gamma read {name!r} failed on {self.chain_url}: {exc}") from exc

    def _wallet(self):
        hotkey_file = (
            Path.home() / ".bittensor" / "wallets" / self.wallet_name / "hotkeys" / self.wallet_hotkey
        )
        if not hotkey_file.exists():
            raise WalletUnavailable(
                f"no Bittensor wallet hotkey at {hotkey_file}; create one with "
                f"`btcli wallet new_hotkey --wallet {self.wallet_name} "
                f"--wallet-hotkey {self.wallet_hotkey}` (and fund the coldkey) "
                f"before listing TRACEWARDEN as a gamma service on {self.chain_url}"
            )
        from bittensor.wallet import Wallet  # noqa: PLC0415 — lazy, documented v11 surface

        return Wallet(name=self.wallet_name, hotkey=self.wallet_hotkey)

    def _resolve_hotkey(self, hotkey: str | None) -> str:
        if hotkey:
            return hotkey
        wallet = self._wallet()
        return str(wallet.hotkey.ss58_address)

    # -- Reads (free, unsigned, work without a wallet) ----------------------

    def deposit(self, netuid: int, hotkey: str | None = None) -> GammaDeposit | None:
        """The gamma deposit at a hotkey, or None when no deposit exists."""
        hotkey = self._resolve_hotkey(hotkey)
        row = self._read("gamma_deposit", netuid=netuid, hotkey_ss58=hotkey)
        if row is None:
            return None
        mapping = row if isinstance(row, dict) else vars(row)
        cap = mapping.get("daily_spend_cap")
        return GammaDeposit(
            netuid=netuid,
            hotkey=hotkey,
            coldkey=str(mapping.get("coldkey", "")),
            balance_gamma=float(mapping.get("balance", 0.0)),
            daily_spend_cap_gamma=None if not cap else float(cap),
            spendable_gamma=float(mapping.get("spendable", 0.0)),
            read_at=datetime.now(UTC),
        )

    def spent_by(self, netuid: int, customer_hotkey: str, service_hotkey: str | None = None) -> float:
        """Gamma units a customer hotkey has spent at a service hotkey.

        This is the on-chain usage row: our metering reconciles billed
        analyses against it rather than trusting an internal counter alone.
        """
        service_hotkey = self._resolve_hotkey(service_hotkey)
        value = self._read(
            "gamma_spent",
            netuid=netuid,
            service_hotkey_ss58=service_hotkey,
            hotkey_ss58=customer_hotkey,
        )
        return float(value or 0.0)

    def mint_quote(self, netuid: int, amount_tao: float) -> MintQuote:
        """What minting ``amount_tao`` would give now.

        Raises :class:`GammaDisabled` while the chain has gamma minting
        disabled — a real state on testnet today, not an error to swallow.
        """
        if amount_tao <= 0:
            raise ValueError("amount_tao must be positive")
        try:
            row = self._subtensor.read("quote_mint_gamma", netuid=netuid, amount_tao=amount_tao)
        except Exception as exc:  # noqa: BLE001 — the SDK maps the dispatch error
            if "disabled" in str(exc).lower():
                raise GammaDisabled(str(exc)) from exc
            raise GammaChainError(f"mint quote failed on {self.chain_url}: {exc}") from exc
        values = row if isinstance(row, (list, tuple)) else getattr(row, "values", row)
        alpha, value_usd, gamma = (float(v) for v in list(values)[:3])
        return MintQuote(netuid=netuid, amount_tao=amount_tao, alpha=alpha, value_usd=value_usd, gamma_units=gamma)

    def service_listing(self, netuid: int, hotkey: str | None = None) -> str | None:
        """The service URL registered for a hotkey on the subnet, if any."""
        hotkey = self._resolve_hotkey(hotkey)
        services = self._read("services", netuid=netuid)
        if isinstance(services, dict):
            entry = services.get(hotkey)
            return str(entry) if entry else None
        for item in services or []:
            keys = item if isinstance(item, dict) else {}
            if str(keys.get("hotkey", "")) == hotkey:
                return str(keys.get("url", "")) or None
        return None

    # -- Write (gated, plan/execute, never faked) ---------------------------

    def set_service(self, netuid: int, url: str) -> datetime:
        """List TRACEWARDEN's service URL at the wallet's hotkey.

        Goes through the documented intent pipeline; with an unfunded or
        unregistered wallet this refuses with the SDK's preflight error and
        spends nothing.
        """
        if not url.startswith(("http://", "https://")):
            raise ValueError("service url must be an http(s) URL")
        # Refuse on the missing wallet before importing the SDK, so the
        # actionable error (create/fund a wallet) wins over the ambient one.
        wallet = self._wallet()
        bittensor = self._require_sdk()
        intent = bittensor.intents.build("set_service", {"netuid": netuid, "url": url})
        try:
            plan = self._subtensor.plan(intent, wallet)
            if not getattr(plan, "ok", True):
                error = getattr(plan, "error", None)
                raise GammaChainError(
                    "set_service plan rejected: "
                    f"{getattr(error, 'code', 'unknown')} — {getattr(error, 'remediation', plan)}"
                )
            result = self._subtensor.execute(intent, wallet)
        except GammaChainError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise GammaChainError(f"set_service failed: {exc}") from exc
        if not getattr(result, "success", True):
            error = getattr(result, "error", None)
            raise GammaChainError(
                "set_service rejected by chain: "
                f"{getattr(error, 'code', 'unknown')} — "
                f"{getattr(error, 'remediation', None) or getattr(error, 'message', result)}"
            )
        return datetime.now(UTC)
