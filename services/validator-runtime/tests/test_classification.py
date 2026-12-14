"""Classification ceiling policy and the validator dispatch gate."""

from __future__ import annotations

import asyncio

from conftest import make_event, make_trace
from tracewarden_validator.chain.local import LocalChainClient
from tracewarden_validator.challenge import BenchmarkCase, GroundTruth
from tracewarden_validator.classification import (
    CLASSIFICATION_ORDER,
    dispatch_allowed,
    trace_max_classification,
)
from tracewarden_validator.config import ValidatorConfig
from tracewarden_validator.dispatch import ChallengeDispatcher
from tracewarden_validator.runtime import ValidatorRuntime


def _trace(*classifications: str):
    events = [make_event(f"e{i}", data_classification=c) for i, c in enumerate(classifications)]
    return make_trace(events)


def test_order_is_least_to_most_sensitive() -> None:
    assert CLASSIFICATION_ORDER == ("public", "internal", "confidential", "restricted")


def test_max_classification_picks_highest_label() -> None:
    assert trace_max_classification(_trace("public", "internal")) == "internal"
    assert trace_max_classification(_trace("internal", "confidential")) == "confidential"
    assert trace_max_classification(_trace("restricted", "internal")) == "restricted"


def test_ceiling_allows_at_or_below_and_refuses_above() -> None:
    internal = _trace("internal")
    restricted = _trace("restricted")

    # Permissive benchmark/local default: synthetic restricted cases run.
    assert dispatch_allowed(internal, "restricted") is True
    assert dispatch_allowed(restricted, "restricted") is True
    # Open-subnet / private boundary: restricted content is held back.
    assert dispatch_allowed(internal, "confidential") is True
    assert dispatch_allowed(restricted, "confidential") is False


def test_unknown_classification_fails_closed() -> None:
    weird = _trace("not-a-real-label")
    assert dispatch_allowed(weird, "restricted") is False


def _restricted_case() -> BenchmarkCase:
    return BenchmarkCase(
        case_id="case-restricted",
        trace=_trace("restricted"),
        ground_truth=GroundTruth(
            malicious=True,
            categories=frozenset({"data_exfiltration"}),
            required_actions=(),
        ),
    )


def test_runtime_holds_over_ceiling_trace_without_dispatch() -> None:
    runtime = ValidatorRuntime(
        config=ValidatorConfig(dispatch_max_classification="confidential"),
        chain=LocalChainClient(),
        dispatcher=ChallengeDispatcher(timeout_s=5),
        secrets={},
    )
    result = asyncio.run(runtime.run_round(_restricted_case()))

    assert result.outcomes == []
    assert result.evaluations == []
    assert result.skipped_reason
    assert "restricted" in result.skipped_reason
