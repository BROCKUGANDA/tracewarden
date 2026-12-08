"""Deterministic in-memory ChainClient for tests and local development.

Everything it returns was explicitly registered with it; it never
synthesizes miners, stakes or blocks. ``block`` advances only when a
mutation happens, one block per mutation, starting from the configured
genesis block.
"""

from __future__ import annotations

from datetime import datetime, timezone

from tracewarden_validator.chain.client import (
    ChallengeRotation,
    MetagraphSnapshot,
    MinerEndpoint,
    RegistrationInfo,
    WeightSubmission,
)


class LocalChainClient:
    def __init__(self, *, genesis_block: int = 1, now: datetime | None = None) -> None:
        self._block = genesis_block
        self._now = now or datetime(2026, 1, 1, tzinfo=timezone.utc)
        self._miners: dict[tuple[int, str], MinerEndpoint] = {}
        self._validators: dict[int, set[str]] = {}
        self._submissions: dict[int, list[WeightSubmission]] = {}
        self._rotations: dict[int, ChallengeRotation] = {}

    # -- helpers -----------------------------------------------------------
    def _tick(self) -> int:
        self._block += 1
        return self._block

    @property
    def block(self) -> int:
        return self._block

    # -- ChainClient -------------------------------------------------------
    def metagraph(self, netuid: int) -> MetagraphSnapshot:
        miners = tuple(sorted(
            (m for (n, _), m in self._miners.items() if n == netuid),
            key=lambda m: m.uid,
        ))
        return MetagraphSnapshot(
            netuid=netuid,
            block=self._block,
            captured_at=self._now,
            miners=miners,
            validator_hotkeys=tuple(sorted(self._validators.get(netuid, ()))),
        )

    def register(self, hotkey: str, netuid: int, endpoint_url: str) -> RegistrationInfo:
        if not hotkey or not endpoint_url:
            raise ValueError("hotkey and endpoint_url are required")
        existing = self.registration(hotkey, netuid)
        if existing.registered:
            return existing
        used_uids = {uid for (n, _), m in self._miners.items() if n == netuid for uid in [m.uid]}
        uid = 0
        while uid in used_uids:
            uid += 1
        self._miners[(netuid, hotkey)] = MinerEndpoint(hotkey=hotkey, uid=uid, base_url=endpoint_url)
        self._tick()
        return RegistrationInfo(hotkey=hotkey, registered=True, uid=uid)

    def registration(self, hotkey: str, netuid: int) -> RegistrationInfo:
        miner = self._miners.get((netuid, hotkey))
        if miner is None:
            return RegistrationInfo(hotkey=hotkey, registered=False)
        return RegistrationInfo(hotkey=hotkey, registered=True, uid=miner.uid, stake=miner.stake)

    def add_validator(self, hotkey: str, netuid: int) -> None:
        self._validators.setdefault(netuid, set()).add(hotkey)
        self._tick()

    def submit_weights(self, netuid: int, weights: dict[str, int]) -> WeightSubmission:
        known = {hk for (n, hk) in self._miners if n == netuid}
        unknown = set(weights) - known
        if unknown:
            raise ValueError(f"weights for unregistered hotkeys: {sorted(unknown)}")
        submission = WeightSubmission(
            netuid=netuid,
            weights=dict(weights),
            submitted_at=self._now,
            block=self._tick(),
            tx_hash=f"local-{self._block:08d}",
        )
        self._submissions.setdefault(netuid, []).append(submission)
        return submission

    def last_weight_submission(self, netuid: int) -> WeightSubmission | None:
        subs = self._submissions.get(netuid)
        return subs[-1] if subs else None

    def weight_submissions(self, netuid: int) -> tuple[WeightSubmission, ...]:
        return tuple(self._submissions.get(netuid, ()))

    def set_challenge_rotation(self, netuid: int, rotation: ChallengeRotation) -> None:
        self._rotations[netuid] = rotation
        self._tick()

    def challenge_rotation(self, netuid: int) -> ChallengeRotation:
        return self._rotations.get(netuid, ChallengeRotation(rotation_id="rotation-0"))
