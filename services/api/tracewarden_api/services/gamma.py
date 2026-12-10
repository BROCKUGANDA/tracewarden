"""Gamma balance reads via the Bittensor SDK (lazy, optional dependency).

The API image does not bundle the SDK by default; gamma reads then fail
with 503 `gamma-unavailable` instead of fabricating balances. Install
``bittensor>=11,<12`` in the API environment to enable them.
"""

from __future__ import annotations

from typing import Any, Protocol

from tracewarden_api.problems import ProblemError


class GammaReader(Protocol):
    """Read-side gamma queries used by the balance endpoint."""

    def deposit(self, netuid: int, hotkey_ss58: str) -> dict[str, Any] | None:
        """Deposit at (netuid, hotkey), or None when no deposit exists."""
        ...

    def spent_at_service(
        self, netuid: int, hotkey_ss58: str, service_hotkey_ss58: str
    ) -> str:
        """Total gamma (decimal string) the hotkey has spent at a service."""
        ...


class SdkGammaReader:
    def __init__(self, network: str) -> None:
        self._network = network
        self._gamma: Any = None

    def _client(self) -> Any:
        if self._gamma is None:
            try:
                import bittensor as bt
            except ImportError as exc:
                raise ProblemError(
                    503,
                    "gamma-unavailable",
                    "Gamma reads unavailable",
                    detail="bittensor SDK is not installed in the API environment",
                ) from exc
            self._gamma = bt.Subtensor(network=self._network).gamma
        return self._gamma

    def deposit(self, netuid: int, hotkey_ss58: str) -> dict[str, Any] | None:
        try:
            result = self._client().gamma_deposit(netuid=netuid, hotkey_ss58=hotkey_ss58)
        except ProblemError:
            raise
        except Exception as exc:  # noqa: BLE001 — chain/transport errors surface as 503
            raise ProblemError(
                503, "gamma-unavailable", "Gamma reads unavailable", detail=str(exc)[:300]
            ) from exc
        return result if isinstance(result, dict) else None

    def spent_at_service(
        self, netuid: int, hotkey_ss58: str, service_hotkey_ss58: str
    ) -> str:
        try:
            result = self._client().gamma_spent(
                netuid=netuid,
                hotkey_ss58=hotkey_ss58,
                service_hotkey_ss58=service_hotkey_ss58,
            )
        except ProblemError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProblemError(
                503, "gamma-unavailable", "Gamma reads unavailable", detail=str(exc)[:300]
            ) from exc
        return str(result)
