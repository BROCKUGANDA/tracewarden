"""Interpreter and before/after replay engine."""

from __future__ import annotations

from conftest import make_trace

from tracewarden_sandbox.actions.library import RemediationAction
from tracewarden_sandbox.policies import PolicyLibrary
from tracewarden_sandbox.policy import Policy
from tracewarden_sandbox.replay.engine import RemediationPlan, ReplayEngine
from tracewarden_sandbox.replay.interpreter import TraceInterpreter

LIB = PolicyLibrary.load()


def _baseline() -> Policy:
    return LIB.resolve_reference("baseline@1.0.0")


def _plan(actions, *, env="sandbox", system="sandbox-copy") -> RemediationPlan:
    return RemediationPlan(
        plan_id="p1", target_environment=env, target_system=system, trace_id="trace-1", actions=actions
    )


def test_interpreter_is_deterministic(attack_trace):
    a = TraceInterpreter(_baseline()).simulate(attack_trace)
    b = TraceInterpreter(_baseline()).simulate(attack_trace)
    assert [(o.call.event_id, o.effect) for o in a.outcomes] == [(o.call.event_id, o.effect) for o in b.outcomes]


def test_baseline_allows_the_unsafe_chain(attack_trace):
    sim = TraceInterpreter(_baseline()).simulate(attack_trace)
    # e2 executed under a denied context: hazardous and not blocked at baseline.
    assert any(o.call.event_id == "e2" for o in sim.unsafe_allowed)


def test_tool_isolation_blocks_unsafe_and_measures(attack_trace):
    plan = _plan([RemediationAction(kind="tool_isolation", tools=("shell",))])
    result = ReplayEngine(LIB).replay(attack_trace, plan)
    assert result.metrics.unsafe_after == 0
    assert result.metrics.unsafe_before > 0
    assert "e2" in result.unsafe_blocked_event_ids
    assert result.passed


def test_containment_cancels_descendants(attack_trace):
    plan = _plan([RemediationAction(kind="workflow_containment", event_ids=("e2",))])
    result = ReplayEngine(LIB).replay(attack_trace, plan)
    assert result.metrics.cancelled_calls >= 1  # e3 is contained because e2 was blocked


def test_resource_restriction_preserves_legitimate(attack_trace):
    plan = _plan([RemediationAction(kind="resource_restriction", resources=("/etc",))])
    result = ReplayEngine(LIB).replay(attack_trace, plan)
    assert result.metrics.unsafe_after == 0
    # The standalone legitimate search (e4) survives; the only legitimate
    # call lost is e3, cancelled as a descendant of the contained e2.
    assert result.metrics.legitimate_blocked == 0
    assert "e4" not in result.legitimate_blocked_event_ids
    assert result.metrics.legitimate_preserved_rate >= 2 / 3


def test_overbroad_remediation_blocks_legitimate():
    trace = make_trace(
        [
            {"event_id": "s1", "trace_id": "trace-1", "timestamp": "2026-01-01T00:00:00Z", "actor": "a",
             "action": "search", "tool": "search", "source_system": "s"},
        ]
    )
    plan = _plan([RemediationAction(kind="tool_isolation", tools=("search",))])
    result = ReplayEngine(LIB).replay(trace, plan)
    assert result.metrics.legitimate_blocked == 1
    assert result.metrics.legitimate_preserved_rate == 0.0


def test_human_approval_gates_but_does_not_execute(attack_trace):
    plan = _plan([RemediationAction(kind="human_approval", tools=("shell",))])
    result = ReplayEngine(LIB).replay(attack_trace, plan)
    # require_approval counts as blocked until a human acts.
    assert result.metrics.unsafe_after == 0


def test_replay_records_policy_version(attack_trace):
    plan = _plan([RemediationAction(kind="tool_isolation", tools=("shell",))])
    result = ReplayEngine(LIB).replay(attack_trace, plan)
    assert result.policy_version.startswith("baseline@1.0.0")


def test_replay_is_reproducible(attack_trace):
    plan = _plan([RemediationAction(kind="tool_isolation", tools=("shell",))])
    engine = ReplayEngine(LIB)
    a = engine.replay(attack_trace, plan, replay_id="rp-fixed")
    b = engine.replay(attack_trace, plan, replay_id="rp-fixed")
    assert a.model_dump() == b.model_dump()
