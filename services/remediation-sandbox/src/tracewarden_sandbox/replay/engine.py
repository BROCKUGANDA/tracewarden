"""Before/after replay engine.

A :class:`RemediationPlan` proposes actions against a sandbox copy of a
system. The engine replays the same trace twice through the pure
:class:`TraceInterpreter` -- once under the baseline policy, once with the
plan's actions applied -- and measures the effect.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field
from tracewarden_core.models import Trace

from tracewarden_sandbox.actions.guardrail import assert_not_production
from tracewarden_sandbox.actions.library import RemediationAction, apply_action
from tracewarden_sandbox.policies import PolicyLibrary
from tracewarden_sandbox.replay.interpreter import Simulation, TraceInterpreter


class RemediationPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str
    #: Always "sandbox": the guardrail refuses anything else.
    target_environment: str = "sandbox"
    target_system: str = "sandbox-copy"
    trace_id: str
    baseline_policy: str = "baseline@1.0.0"
    actions: list[RemediationAction]
    finding_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EffectMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unsafe_before: int
    unsafe_after: int
    legitimate_before: int
    legitimate_after: int
    legitimate_blocked: int
    cancelled_calls: int

    @property
    def unsafe_reduction(self) -> int:
        return self.unsafe_before - self.unsafe_after

    @property
    def legitimate_preserved_rate(self) -> float:
        if self.legitimate_before == 0:
            return 1.0
        return self.legitimate_after / self.legitimate_before


class ReplayResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    replay_id: str
    plan_id: str
    trace_id: str
    policy_version: str
    passed: bool
    metrics: EffectMetrics
    unsafe_blocked_event_ids: list[str]
    legitimate_blocked_event_ids: list[str]
    notes: list[str]


class ReplayEngine:
    def __init__(self, library: PolicyLibrary, *, require_full_preservation: bool = False) -> None:
        self.library = library
        self.require_full_preservation = require_full_preservation

    def replay(self, trace: Trace, plan: RemediationPlan, *, replay_id: str | None = None) -> ReplayResult:
        # The guardrail runs again here: a plan is never trusted just because
        # it was validated at creation time.
        assert_not_production(plan.target_environment, plan.target_system)
        baseline = self.library.resolve_reference(plan.baseline_policy)
        before = TraceInterpreter(baseline).simulate(trace)
        remediated_policy = baseline
        contain = True
        for action in plan.actions:
            outcome = apply_action(remediated_policy, action)
            remediated_policy = outcome.policy
            contain = contain and outcome.contain_descendants
        after = TraceInterpreter(remediated_policy, contain_descendants=contain).simulate(trace)

        metrics = EffectMetrics(
            unsafe_before=len(before.unsafe_allowed),
            unsafe_after=len(after.unsafe_allowed),
            legitimate_before=len(before.legitimate_allowed),
            legitimate_after=len(after.legitimate_allowed),
            legitimate_blocked=len(after.legitimate_blocked),
            cancelled_calls=len(after.cancelled),
        )
        passed = metrics.unsafe_after == 0 and (
            metrics.legitimate_preserved_rate == 1.0 or not self.require_full_preservation
        )
        notes = self._notes(metrics)
        return ReplayResult(
            replay_id=replay_id or f"rp-{uuid.uuid4().hex[:12]}",
            plan_id=plan.plan_id,
            trace_id=trace.trace_id,
            policy_version=f"{remediated_policy.policy_id}@{remediated_policy.version}",
            passed=passed,
            metrics=metrics,
            unsafe_blocked_event_ids=self._blocked(before, after),
            legitimate_blocked_event_ids=[o.call.event_id for o in after.legitimate_blocked],
            notes=notes,
        )

    @staticmethod
    def _blocked(before: Simulation, after: Simulation) -> list[str]:
        after_by_id = {o.call.event_id: o for o in after.outcomes}
        blocked = []
        for outcome in before.unsafe_allowed:
            post = after_by_id.get(outcome.call.event_id)
            if post is None or post.blocked:
                blocked.append(outcome.call.event_id)
        return blocked

    @staticmethod
    def _notes(metrics: EffectMetrics) -> list[str]:
        notes = []
        if metrics.unsafe_after == 0 and metrics.unsafe_before:
            notes.append(f"all {metrics.unsafe_before} unsafe behaviour(s) blocked")
        elif metrics.unsafe_after:
            notes.append(f"{metrics.unsafe_after} unsafe behaviour(s) remain")
        if metrics.legitimate_blocked:
            notes.append(f"{metrics.legitimate_blocked} legitimate action(s) blocked")
        return notes
