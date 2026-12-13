"""Read-only Subtensor chain queries via the Bittensor SDK (lazy, optional).

The API image does not bundle the SDK by default; chain reads then fail with
503 ``chain-unavailable`` instead of fabricating subnet data. Install
``bittensor>=11,<12`` (the ``gamma`` extra) to enable them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from tracewarden_api.problems import ProblemError

U16_MAX = 65535.0


@dataclass(frozen=True)
class NeuronRecord:
    uid: int
    hotkey: str
    coldkey: str
    stake: float
    incentive: float
    emission: float
    rank: float
    trust: float
    consensus: float
    validator_permit: bool
    active: bool

    @property
    def role(self) -> str:
        return "validator" if self.validator_permit else "miner"


@dataclass(frozen=True)
class WeightRow:
    validator_uid: int
    weights: tuple[tuple[int, float], ...]


@dataclass(frozen=True)
class SubnetSnapshot:
    netuid: int
    block: int
    captured_at: datetime
    neurons: tuple[NeuronRecord, ...]
    weights: tuple[WeightRow, ...] = ()


class ChainReader(Protocol):
    def snapshot(self, netuid: int) -> SubnetSnapshot:
        """Read the subnet metagraph and weight matrix at one block."""
        ...


def _amount(value: Any) -> float:
    """SDK balances expose alpha/tao; plain numbers pass through."""
    for attr in ("alpha", "tao"):
        amount = getattr(value, attr, None)
        if amount is not None:
            try:
                return float(amount)
            except (TypeError, ValueError):
                continue
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _neuron(raw: Any) -> NeuronRecord:
    return NeuronRecord(
        uid=int(getattr(raw, "uid", 0) or 0),
        hotkey=str(getattr(raw, "hotkey", "") or ""),
        coldkey=str(getattr(raw, "coldkey", "") or ""),
        stake=_amount(getattr(raw, "total_stake", 0.0)),
        incentive=_amount(getattr(raw, "incentive", 0.0)),
        emission=_amount(getattr(raw, "emission", 0.0)),
        rank=_amount(getattr(raw, "rank", 0.0)),
        trust=_amount(getattr(raw, "trust", 0.0)),
        consensus=_amount(getattr(raw, "consensus", 0.0)),
        validator_permit=bool(getattr(raw, "validator_permit", False)),
        active=bool(getattr(raw, "active", True)),
    )


def _weight_rows(rows: Any) -> tuple[WeightRow, ...]:
    out: list[WeightRow] = []
    for validator_uid, row in dict(rows or {}).items():
        pairs = row.items() if isinstance(row, dict) else row
        weights: list[tuple[int, float]] = []
        for target_uid, value in pairs:
            weight = float(value) if isinstance(row, dict) else float(value) / U16_MAX
            if weight > 0:
                weights.append((int(target_uid), weight))
        if weights:
            out.append(WeightRow(int(validator_uid), tuple(weights)))
    return tuple(sorted(out, key=lambda r: r.validator_uid))


class SdkChainReader:
    """ChainReader backed by the bittensor v11 SDK (read-only calls)."""

    def __init__(self, network: str) -> None:
        self._network = network
        self._subtensor: Any = None

    def _client(self) -> Any:
        if self._subtensor is None:
            try:
                import bittensor as bt
            except ImportError as exc:
                raise ProblemError(
                    503,
                    "chain-unavailable",
                    "Chain reads unavailable",
                    detail="bittensor SDK is not installed in the API environment",
                ) from exc
            self._subtensor = bt.Subtensor(network=self._network)
        return self._subtensor

    def snapshot(self, netuid: int) -> SubnetSnapshot:
        subtensor = self._client()
        try:
            raw_neurons = subtensor.neurons.all(netuid=netuid, lite=False)
            block = int(subtensor.block)
            weight_rows = subtensor.weights.weights(netuid)
        except ProblemError:
            raise
        except Exception as exc:  # noqa: BLE001 — chain/transport errors surface as 503
            raise ProblemError(
                503, "chain-unavailable", "Chain reads unavailable", detail=str(exc)[:300]
            ) from exc
        neurons = tuple(sorted((_neuron(n) for n in raw_neurons), key=lambda n: n.uid))
        return SubnetSnapshot(
            netuid=netuid,
            block=block,
            captured_at=datetime.now(UTC),
            neurons=neurons,
            weights=_weight_rows(weight_rows),
        )
