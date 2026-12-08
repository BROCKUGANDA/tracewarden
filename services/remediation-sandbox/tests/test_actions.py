"""Each remediation action kind transforms a policy and changes replay."""

from __future__ import annotations

import pytest

from tracewarden_sandbox.actions.library import ActionKind, RemediationAction, apply_action
from tracewarden_sandbox.policies import PolicyLibrary
from tracewarden_sandbox.policy import Policy

LIB = PolicyLibrary.load()


def _baseline() -> Policy:
    return LIB.resolve_reference("baseline@1.0.0")


ALL_KINDS = list(ActionKind)


@pytest.mark.parametrize("kind", ALL_KINDS)
def test_every_action_adds_or_changes_something(kind):
    action = RemediationAction(
        kind=kind, tools=("shell",), resources=("/etc",), event_ids=("e2",), from_step=0
    )
    outcome = apply_action(_baseline(), action)
    changed = (
        len(outcome.policy.rules) > len(_baseline().rules)
        or outcome.policy.allowed_tools != _baseline().allowed_tools
        or not outcome.contain_descendants
    )
    assert changed, f"{kind} had no effect"
    assert outcome.note


def test_action_ids_are_stable():
    action = RemediationAction(kind="tool_isolation", tools=("shell",))
    assert action.rule_id == "rem-tool_isolation-shell"


def test_policy_modification_respects_effect_param():
    action = RemediationAction(kind="policy_modification", tools=("shell",), params={"effect": "require_approval"})
    outcome = apply_action(_baseline(), action)
    assert outcome.policy.rules[-1].effect.value == "require_approval"


def test_tool_isolation_narrows_allowed_tools():
    policy = LIB.resolve_reference("least-privilege@1.0.0")
    outcome = apply_action(policy, RemediationAction(kind="tool_isolation", tools=("web_fetch",)))
    assert "web_fetch" not in outcome.policy.allowed_tools


def test_resource_restriction_uses_prefixes():
    action = RemediationAction(kind="resource_restriction", resources=("/etc",))
    outcome = apply_action(_baseline(), action)
    assert outcome.policy.rules[-1].resource_prefixes == ("/etc",)


def test_credential_rotation_invalidates_confidential_use():
    action = RemediationAction(kind="credential_rotation", tools=("shell",))
    outcome = apply_action(_baseline(), action)
    assert outcome.policy.rules[-1].min_classification == "confidential"


def test_apply_is_pure():
    policy = _baseline()
    before = policy.model_dump()
    apply_action(policy, RemediationAction(kind="human_approval", tools=("shell",)))
    assert policy.model_dump() == before
