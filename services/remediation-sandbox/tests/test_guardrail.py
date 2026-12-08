"""Production isolation guardrail: only sandbox targets are ever permitted."""

from __future__ import annotations

import pytest
from conftest import make_trace

from tracewarden_sandbox.actions.guardrail import (
    ProductionTargetError,
    assert_not_production,
    is_production,
)
from tracewarden_sandbox.actions.library import RemediationAction
from tracewarden_sandbox.policies import PolicyLibrary
from tracewarden_sandbox.replay.engine import RemediationPlan, ReplayEngine


def test_sandbox_target_is_permitted():
    assert_not_production("sandbox", "sandbox-copy")


@pytest.mark.parametrize("env", ["production", "prod", "PROD", "live", "prd", "staging"])
def test_non_sandbox_environments_are_rejected(env):
    with pytest.raises(ProductionTargetError):
        assert_not_production(env)


@pytest.mark.parametrize("system", ["prod-db-primary", "billing-production", "prd-api", "Payments-PROD"])
def test_production_named_system_is_rejected_even_in_sandbox(system):
    assert is_production("sandbox", system)
    with pytest.raises(ProductionTargetError):
        assert_not_production("sandbox", system)


def test_plan_targeting_production_cannot_be_replayed(attack_trace):
    plan = RemediationPlan(
        plan_id="p-prod",
        target_environment="production",
        target_system="prod-api",
        trace_id=attack_trace.trace_id,
        actions=[RemediationAction(kind="tool_isolation", tools=("shell",))],
    )
    with pytest.raises(ProductionTargetError):
        ReplayEngine(PolicyLibrary.load()).replay(attack_trace, plan)


def test_guardrail_runs_even_if_plan_was_built_bypassing_validation(attack_trace):
    # model_construct skips validators; the replay-time guardrail must still fire.
    plan = RemediationPlan.model_construct(
        plan_id="p-bypass",
        target_environment="prod",
        target_system="prod-db",
        trace_id=attack_trace.trace_id,
        baseline_policy="baseline@1.0.0",
        actions=[],
        finding_id=None,
        created_at=None,
    )
    with pytest.raises(ProductionTargetError):
        ReplayEngine(PolicyLibrary.load()).replay(make_trace(attack_trace.events), plan)
