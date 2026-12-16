"""Validator --loop: rounds repeat, submission stays interval-gated."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from tracewarden_validator.__main__ import _run_loop
from tracewarden_validator.chain.client import (
    MetagraphSnapshot,
    WeightSubmission,
)
from tracewarden_validator.config import ValidatorConfig
from tracewarden_validator.dispatch import ChallengeDispatcher
from tracewarden_validator.runtime import AggregateScore, ValidatorRuntime


class _StubRuntime:
    def __init__(self) -> None:
        self.rounds_run = 0
        self.submits = 0

    async def run_round(self, case):  # noqa: ANN001 — duck-typed stub
        self.rounds_run += 1
        return object()

    def aggregate(self, rounds):  # noqa: ANN001 — duck-typed stub
        return [
            AggregateScore(
                hotkey="miner-1",
                mean_composite=0.5,
                evaluations=1,
                suspicion_flags=(),
                effective_score=0.5,
            )
        ]

    def submit_weights(self, aggregates):  # noqa: ANN001 — duck-typed stub
        self.submits += 1
        return WeightSubmission(
            netuid=3,
            weights={"miner-1": 65535},
            submitted_at=datetime.now(UTC),
            block=1000 + self.submits,
            tx_hash=f"tx-{self.submits}",
        )


@pytest.mark.asyncio
async def test_run_loop_repeats_rounds_and_submits(capsys):
    runtime = _StubRuntime()
    stop = None  # created inside _run_loop
    result = await _run_loop(
        runtime, [object()], submit=True, interval_s=0.0, max_rounds=3, stop_event=stop
    )
    assert result == 0
    assert runtime.rounds_run == 3
    assert runtime.submits == 3
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert len(lines) == 3
    assert '"tx-3"' in lines[-1]


@pytest.mark.asyncio
async def test_run_loop_without_submit_never_submits():
    runtime = _StubRuntime()
    await _run_loop(runtime, [object()], submit=False, interval_s=0.0, max_rounds=2)
    assert runtime.submits == 0


class _StubChain:
    def __init__(self, *, last_block: int | None, block: int = 1000) -> None:
        self.last_block = last_block
        self.block = block
        self.submitted = 0

    def metagraph(self, netuid: int) -> MetagraphSnapshot:
        return MetagraphSnapshot(
            netuid=netuid, block=self.block, captured_at=datetime.now(UTC), miners=()
        )

    def last_weight_submission(self, netuid: int) -> WeightSubmission | None:
        if self.last_block is None:
            return None
        return WeightSubmission(
            netuid=netuid,
            weights={},
            submitted_at=datetime.now(UTC),
            block=self.last_block,
        )

    def submit_weights(self, netuid: int, weights: dict[str, int]) -> WeightSubmission:
        self.submitted += 1
        return WeightSubmission(
            netuid=netuid,
            weights=weights,
            submitted_at=datetime.now(UTC),
            block=self.block,
            tx_hash="tx-real",
        )


def _runtime(chain: _StubChain) -> ValidatorRuntime:
    return ValidatorRuntime(
        config=ValidatorConfig(netuid=3, validator_hotkey="val-1", min_weight_submission_interval_blocks=100),
        chain=chain,  # type: ignore[arg-type]
        dispatcher=ChallengeDispatcher(),
        secrets={},
    )


def _aggregates() -> list[AggregateScore]:
    return [
        AggregateScore(
            hotkey="miner-1",
            mean_composite=1.0,
            evaluations=1,
            suspicion_flags=(),
            effective_score=1.0,
        )
    ]


def test_submit_weights_skipped_inside_interval_window():
    chain = _StubChain(last_block=950)  # 50 blocks ago < 100-block tempo
    assert _runtime(chain).submit_weights(_aggregates()) is None
    assert chain.submitted == 0


def test_submit_weights_allowed_after_interval_window():
    chain = _StubChain(last_block=800)  # 200 blocks ago > tempo
    record = _runtime(chain).submit_weights(_aggregates())
    assert record is not None
    assert record.tx_hash == "tx-real"
    assert chain.submitted == 1
