"""ChainClient protocol: the only chain surface the validator depends on.

A Bittensor implementation of this protocol needs the ``bittensor`` SDK
(v11) and a live netuid; see ``bittensor_client.BittensorChainClient``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class MinerEndpoint:
    """Where a registered miner can be reached.

    ``base_url`` comes from a registration record on chain; the validator
    never invents one for an unregistered miner.
    """

    hotkey: str
    uid: int
    base_url: str
    stake: float = 0.0


@dataclass(frozen=True)
class MetagraphSnapshot:
    """Point-in-time view of the subnet's miners and validators."""

    netuid: int
    block: int
    captured_at: datetime
    miners: tuple[MinerEndpoint, ...]
    validator_hotkeys: tuple[str, ...] = ()

    def miner_by_hotkey(self) -> dict[str, MinerEndpoint]:
        return {m.hotkey: m for m in self.miners}


@dataclass(frozen=True)
class WeightSubmission:
    """A set of hotkey -> u16 weights submitted (or recorded) at a block."""

    netuid: int
    weights: dict[str, int]
    submitted_at: datetime
    block: int | None = None
    tx_hash: str | None = None


@dataclass(frozen=True)
class RegistrationInfo:
    hotkey: str
    registered: bool
    uid: int | None = None
    stake: float = 0.0


@dataclass(frozen=True)
class ChallengeRotation:
    """The validator's current challenge set version.

    Rotating challenges between evaluation rounds is what makes a
    duplicated response across rounds suspicious: a miner cannot have
    analyzed a challenge it never received.
    """

    rotation_id: str
    challenge_ids: tuple[str, ...] = field(default_factory=tuple)


@runtime_checkable
class ChainClient(Protocol):
    def metagraph(self, netuid: int) -> MetagraphSnapshot: ...

    def register(self, hotkey: str, netuid: int, endpoint_url: str) -> RegistrationInfo: ...

    def registration(self, hotkey: str, netuid: int) -> RegistrationInfo: ...

    def submit_weights(self, netuid: int, weights: dict[str, int]) -> WeightSubmission: ...

    def last_weight_submission(self, netuid: int) -> WeightSubmission | None: ...

    def challenge_rotation(self, netuid: int) -> ChallengeRotation: ...
