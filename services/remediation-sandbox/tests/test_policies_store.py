"""Policy library resolution and record-store persistence."""

from __future__ import annotations

import pytest

from tracewarden_sandbox.actions.library import RemediationAction
from tracewarden_sandbox.policies import PolicyLibrary, PolicyNotFound
from tracewarden_sandbox.policy import Policy
from tracewarden_sandbox.replay.engine import RemediationPlan, ReplayEngine
from tracewarden_sandbox.store import RecordStore

LIB = PolicyLibrary.load()


def test_library_loads_versioned_policies():
    assert LIB.versions("baseline") == ["1.0.0"]
    assert LIB.resolve_reference("baseline@1.0.0").policy_id == "baseline"


def test_library_resolves_latest_without_version():
    assert LIB.get("least-privilege").version == "1.0.0"


def test_adding_a_new_version_changes_resolution():
    lib = PolicyLibrary.load()
    v2 = Policy(policy_id="baseline", version="2.0.0", rules=[])
    lib.add(v2)
    assert lib.get("baseline").version == "2.0.0"
    assert lib.get("baseline", "1.0.0").version == "1.0.0"


def test_unknown_policy_raises():
    with pytest.raises(PolicyNotFound):
        LIB.resolve_reference("does-not-exist@9.9.9")


def test_store_roundtrips_plan_replay_and_verification(attack_trace):
    store = RecordStore.memory()
    plan = RemediationPlan(
        plan_id="p1", trace_id="trace-1", actions=[RemediationAction(kind="tool_isolation", tools=("shell",))]
    )
    result = ReplayEngine(LIB).replay(attack_trace, plan, replay_id="rp-1")
    store.save_plan(plan)
    store.save_replay(result)
    store.save_verification("vf-1", status="passed", payload=result.model_dump(mode="json"), replay_id="rp-1", plan_id="p1")

    assert store.get_plan("p1")["plan_id"] == "p1"
    assert store.get_replay("rp-1")["passed"] is True
    assert store.list_replays("p1")[0]["replay_id"] == "rp-1"
    assert store.list_verifications("rp-1")[0]["status"] == "passed"
    assert store.count("replays") == 1


def test_store_filters_plans_by_trace(attack_trace):
    store = RecordStore.memory()
    for plan_id, trace_id in (("a", "trace-1"), ("b", "trace-2")):
        store.save_plan(RemediationPlan(plan_id=plan_id, trace_id=trace_id, actions=[]))
    assert [p["plan_id"] for p in store.list_plans("trace-1")] == ["a"]
