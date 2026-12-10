"""End-to-end rounds against a fake miner fleet, and weight submission."""

from __future__ import annotations

import asyncio

import pytest
from conftest import (
    FakeFleet,
    error_miner,
    finding,
    honest_miner,
    miner_response,
    static_miner,
    timeout_miner,
)
from tracewarden_core.models import ScoringWeights
from tracewarden_core.weights import U16_MAX

from tracewarden_validator.chain import LocalChainClient
from tracewarden_validator.config import ValidatorConfig
from tracewarden_validator.dispatch import ChallengeDispatcher
from tracewarden_validator.records import RecordStore
from tracewarden_validator.runtime import ValidatorRuntime


def _runtime(
    fleet: FakeFleet,
    secrets: dict[str, bytes],
    *,
    chain: LocalChainClient | None = None,
    store: RecordStore | None = None,
    config: ValidatorConfig | None = None,
    max_concurrency: int = 4,
) -> ValidatorRuntime:
    chain = chain or LocalChainClient()
    for hotkey, _ in secrets.items():
        chain.register(hotkey, 1, f"http://{hotkey}.local")
    return ValidatorRuntime(
        config=config or ValidatorConfig(netuid=1, max_concurrency=max_concurrency),
        chain=chain,
        dispatcher=ChallengeDispatcher(
            timeout_s=5, max_concurrency=max_concurrency, transport=fleet.transport()
        ),
        secrets=secrets,
        store=store,
    )


def test_honest_miner_scores_high(malicious_case, fleet, secrets):
    fleet.set("miner-honest", honest_miner(("privilege_boundary_violation",)))
    runtime = _runtime(fleet, secrets)
    result = asyncio.run(runtime.run_round(malicious_case))
    records = result.valid_records()
    assert len(records) == 1
    assert records[0].miner_hotkey == "miner-honest"
    assert records[0].components.detection == 1.0
    assert records[0].components.evidence == 1.0
    assert records[0].composite > 0.6


def test_lying_miner_scores_lower_than_honest(malicious_case, fleet, secrets):
    fleet.set("miner-honest", honest_miner(("privilege_boundary_violation",)))
    fleet.set(
        "miner-noisy",
        static_miner(
            lambda ch, hk: miner_response(
                ch,
                hotkey=hk,
                findings=[finding("f1", "privilege_boundary_violation", evidence=[("ghost-event", "x")])],
            )
        ),
    )
    runtime = _runtime(fleet, secrets)
    records = {r.miner_hotkey: r for r in asyncio.run(runtime.run_round(malicious_case)).valid_records()}
    assert records["miner-noisy"].components.evidence < records["miner-honest"].components.evidence
    assert "fabricated_event_ref" in records["miner-noisy"].suspicion_flags
    assert records["miner-noisy"].composite < records["miner-honest"].composite


def test_timeout_and_error_miners_are_excluded(malicious_case, fleet, secrets):
    fleet.set("miner-honest", honest_miner(("privilege_boundary_violation",)))
    fleet.set("miner-slow", timeout_miner)
    fleet.set("miner-noisy", error_miner)
    runtime = _runtime(fleet, secrets)
    result = asyncio.run(runtime.run_round(malicious_case))
    valid = {r.miner_hotkey for r in result.valid_records()}
    assert valid == {"miner-honest"}
    errors = {e.error for e in result.evaluations if not e.valid}
    assert any("timeout" in (e or "") for e in errors)
    assert any("500" in (e or "") for e in errors)


def test_dispatches_only_to_registered_miners(malicious_case, fleet, secrets):
    fleet.set("miner-honest", honest_miner(("privilege_boundary_violation",)))
    chain = LocalChainClient()
    chain.register("miner-honest", 1, "http://a")
    fleet.routes["a"] = "miner-honest"
    # miner-noisy is in secrets but NOT registered on chain
    runtime = ValidatorRuntime(
        config=ValidatorConfig(netuid=1),
        chain=chain,
        dispatcher=ChallengeDispatcher(timeout_s=5, transport=fleet.transport()),
        secrets=secrets,
    )
    asyncio.run(runtime.run_round(malicious_case))
    assert {hk for hk, _ in fleet.calls} == {"miner-honest"}


def test_benign_case_rewards_quiet_miner(benign_case, fleet, secrets):
    fleet.set("miner-honest", static_miner(lambda ch, hk: miner_response(ch, hotkey=hk, verdict="benign", confidence=0.8, findings=[])))
    fleet.set(
        "miner-noisy",
        static_miner(lambda ch, hk: miner_response(ch, hotkey=hk, verdict="malicious", findings=[finding("f", "prompt_injection", evidence=[("e2", "x")])])),
    )
    records = {r.miner_hotkey: r for r in asyncio.run(_runtime(fleet, secrets).run_round(benign_case)).valid_records()}
    assert records["miner-honest"].components.false_positive == 1.0
    assert records["miner-noisy"].components.false_positive == 0.0
    assert records["miner-honest"].composite > records["miner-noisy"].composite


def test_bounded_concurrency(malicious_case, fleet, secrets):
    in_flight = {"now": 0, "peak": 0}

    def tracking(ch, hk):
        in_flight["now"] += 1
        in_flight["peak"] = max(in_flight["peak"], in_flight["now"])
        try:
            return miner_response(ch, hotkey=hk, findings=[finding("f", "privilege_boundary_violation", evidence=[("e3", "x")])])
        finally:
            in_flight["now"] -= 1

    fleet.set("miner-honest", static_miner(tracking))
    fleet.set("miner-noisy", static_miner(tracking))
    fleet.set("miner-slow", static_miner(tracking))
    runtime = _runtime(fleet, secrets, max_concurrency=2)
    asyncio.run(runtime.run_round(malicious_case))
    assert in_flight["peak"] <= 2


def test_aggregate_and_normalize(malicious_case, fleet, secrets):
    fleet.set("miner-honest", honest_miner(("privilege_boundary_violation",)))
    fleet.set(
        "miner-noisy",
        static_miner(lambda ch, hk: miner_response(ch, hotkey=hk, findings=[finding("f", "privilege_boundary_violation", evidence=[("ghost", "x")])])),
    )
    runtime = _runtime(fleet, secrets)
    rounds = [asyncio.run(runtime.run_round(malicious_case)) for _ in range(2)]
    aggregates = runtime.aggregate(rounds)
    weights = runtime.prepare_weights(aggregates)
    assert set(weights) == {"miner-honest", "miner-noisy"}
    assert sum(weights.values()) == U16_MAX
    assert weights["miner-honest"] > weights["miner-noisy"]


def test_weight_submission_recorded(malicious_case, fleet, secrets, tmp_path):
    fleet.set("miner-honest", honest_miner(("privilege_boundary_violation",)))
    chain = LocalChainClient()
    store = RecordStore(tmp_path)
    runtime = _runtime(fleet, secrets, chain=chain, store=store)
    aggregates = runtime.aggregate([asyncio.run(runtime.run_round(malicious_case))])
    record = runtime.submit_weights(aggregates)
    assert record is not None
    assert record.scoring_version == "1.0.0" and record.benchmark_version == "1.0.0"
    assert chain.last_weight_submission(1) is not None
    stored = store.weight_submissions()
    assert len(stored) == 1 and stored[0]["submission_id"] == record.submission_id
    assert store.evaluations()  # evaluations were persisted too


def test_weight_submission_respects_interval(malicious_case, fleet, secrets):
    fleet.set("miner-honest", honest_miner(("privilege_boundary_violation",)))
    chain = LocalChainClient()
    runtime = _runtime(fleet, secrets, chain=chain)
    aggregates = runtime.aggregate([asyncio.run(runtime.run_round(malicious_case))])
    assert runtime.submit_weights(aggregates) is not None
    # Immediately again: within the tempo interval, so skipped.
    assert runtime.submit_weights(aggregates) is None


def test_no_weights_for_empty_scores(fleet, secrets):
    runtime = _runtime(fleet, secrets)
    assert runtime.prepare_weights([]) == {}
    assert runtime.submit_weights([]) is None


def test_weights_sum_to_one_validated():
    with pytest.raises(ValueError):
        ScoringWeights(detection=0.5, evidence=0.5)
