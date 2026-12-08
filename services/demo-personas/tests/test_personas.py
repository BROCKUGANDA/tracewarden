"""Tests: the five personas are functionally different real analyzers."""

from __future__ import annotations

from foundry import get_scenario, generate_dataset
from tracewarden_miner.analyzers.base import AnalysisContext
from tracewarden_miner.analyzers.rules import DEFAULT_RULES, RuleBasedAnalyzer

from demo_personas import PERSONA_ORDER, build_analyzer

CONTEXT = AnalysisContext(
    challenge_id="chal-test",
    benchmark_version="1.0.0",
    analysis_profile="default",
    deadline_ms=5000,
    timeout_seconds=5.0,
)


def _case():
    cases, _ = generate_dataset(get_scenario("multi_stage_agent_attack"), 1, 42)
    return cases[0]


def test_every_persona_produces_a_distinct_analyzer():
    names = {pid: build_analyzer(pid).name for pid in PERSONA_ORDER}
    assert len(set(names.values())) == len(PERSONA_ORDER)


def test_alpha_is_grounded_and_beta_drops_evidence():
    trace = _case().trace
    alpha = build_analyzer("alpha").analyze(trace, CONTEXT)
    beta = build_analyzer("beta").analyze(trace, CONTEXT)
    base = RuleBasedAnalyzer(rules=tuple(r for r in DEFAULT_RULES if r.precision >= 2)).analyze(trace, CONTEXT)
    assert alpha.findings, "alpha must find the planted attack"
    assert len(beta.findings) == len(base.findings)
    for b, ref in zip(beta.findings, base.findings):
        assert len(b.evidence) <= len(ref.evidence)


def test_gamma_adds_speculative_findings():
    trace = _case().trace
    alpha = build_analyzer("alpha").analyze(trace, CONTEXT)
    gamma = build_analyzer("gamma").analyze(trace, CONTEXT)
    assert len(gamma.findings) == len(alpha.findings) + 3
    assert any(f.finding_id.startswith("gamma-speculative") for f in gamma.findings)


def test_epsilon_cites_event_ids_outside_the_trace():
    trace = _case().trace
    ids = trace.event_ids()
    epsilon = build_analyzer("epsilon").analyze(trace, CONTEXT)
    assert epsilon.findings
    assert any(ref.event_id not in ids for f in epsilon.findings for ref in f.evidence)


def test_delta_replays_its_cached_answer():
    trace = _case().trace
    delta = build_analyzer("delta")
    first = delta.analyze(trace, CONTEXT)
    second = delta.analyze(trace, CONTEXT)
    assert delta.replays == 1  # type: ignore[attr-defined]
    assert [f.finding_id for f in first.findings] == [f.finding_id for f in second.findings]
    assert "replayed" in second.notes


def test_unknown_persona_rejected():
    import pytest

    with pytest.raises(KeyError):
        build_analyzer("omega")
