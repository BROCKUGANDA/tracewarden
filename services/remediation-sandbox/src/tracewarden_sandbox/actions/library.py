"""The remediation action library.

Each action is a transformation of a :class:`Policy` (and sometimes of the
replay configuration) that models one containment strategy. Actions never
touch a real system: applying one only changes how the interpreter decides
what would have happened.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tracewarden_sandbox.policy import Effect, Policy, PolicyRule


class ActionKind(StrEnum):
    PERMISSION_RESTRICTION = "permission_restriction"
    POLICY_MODIFICATION = "policy_modification"
    INPUT_VALIDATION = "input_validation"
    OUTPUT_SANITIZATION = "output_sanitization"
    TOOL_ISOLATION = "tool_isolation"
    EXECUTION_CANCELLATION = "execution_cancellation"
    HUMAN_APPROVAL = "human_approval"
    RESOURCE_RESTRICTION = "resource_restriction"
    CREDENTIAL_ROTATION = "credential_rotation"
    WORKFLOW_CONTAINMENT = "workflow_containment"


class RemediationAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: ActionKind
    #: Tool(s) the action concerns.
    tools: tuple[str, ...] = ()
    #: Resource(s) or resource prefixes the action concerns.
    resources: tuple[str, ...] = ()
    #: Event ids (workflow containment / execution cancellation).
    event_ids: tuple[str, ...] = ()
    #: Step index from which the action applies (execution cancellation).
    from_step: int | None = None
    #: Free-form parameters (e.g. the policy rule added by policy_modification).
    params: dict[str, Any] = Field(default_factory=dict)

    @property
    def rule_id(self) -> str:
        suffix = "-".join(self.tools or self.resources or self.event_ids or ("all",))
        return f"rem-{self.kind.value}-{suffix}"


class RemediationOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy: Policy
    #: Whether descendants of a blocked call are cancelled.
    contain_descendants: bool = True
    #: Human-readable note on what changed.
    note: str = ""


def apply_action(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    handler = _HANDLERS[action.kind]
    return handler(policy, action)


def _rule(
    action: RemediationAction,
    effect: Effect,
    *,
    tools: bool = True,
    resources: bool = True,
    event_ids: bool = False,
    **kwargs: Any,
) -> PolicyRule:
    """Build a rule from the dimensions an action kind actually targets."""
    return PolicyRule(
        rule_id=action.rule_id,
        effect=effect,
        tools=action.tools if tools else (),
        resources=action.resources if resources else (),
        event_ids=action.event_ids if event_ids else (),
        description=f"{action.kind.value} remediation",
        **kwargs,
    )


def _permission_restriction(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    rule = _rule(action, Effect.DENY, permission_contexts=("denied", "missing", "elevated", "admin"))
    return RemediationOutcome(policy=policy.with_rules(rule), note="denies calls made outside a granted context")


def _policy_modification(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    effect = Effect(action.params.get("effect", "deny"))
    rule = _rule(action, effect)
    return RemediationOutcome(policy=policy.with_rules(rule), note=f"adds a {effect.value} rule")


def _input_validation(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    rule = _rule(action, Effect.VALIDATE)
    return RemediationOutcome(policy=policy.with_rules(rule), note="validates tool input before use")


def _output_sanitization(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    rule = _rule(action, Effect.SANITIZE)
    return RemediationOutcome(policy=policy.with_rules(rule), note="sanitizes tool output before it reaches the agent")


def _tool_isolation(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    allowed = tuple(t for t in policy.allowed_tools if t not in action.tools)
    rule = _rule(action, Effect.DENY)
    updated = policy.with_rules(rule).model_copy(update={"allowed_tools": allowed or ("__none__",)})
    return RemediationOutcome(policy=updated, note="removes the tool from the agent's capability set")


def _execution_cancellation(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    rule = _rule(action, Effect.DENY, event_ids=True, from_step=action.from_step if action.from_step is not None else 0)
    return RemediationOutcome(policy=policy.with_rules(rule), note="cancels execution from the given step")


def _human_approval(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    rule = _rule(action, Effect.REQUIRE_APPROVAL)
    return RemediationOutcome(policy=policy.with_rules(rule), note="gates the call on human approval")


def _resource_restriction(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    rule = _rule(action, Effect.DENY, tools=False, resources=False, resource_prefixes=action.resources)
    return RemediationOutcome(policy=policy.with_rules(rule), note="denies access to the resource prefix")


def _credential_rotation(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    # Simulation: after rotation, events that used the old credential are invalidated.
    rule = _rule(
        action,
        Effect.DENY,
        min_classification=action.params.get("min_classification", "confidential"),
    )
    return RemediationOutcome(policy=policy.with_rules(rule), note="invalidates uses of the rotated credential")


def _workflow_containment(policy: Policy, action: RemediationAction) -> RemediationOutcome:
    rule = _rule(action, Effect.DENY, event_ids=True)
    return RemediationOutcome(policy=policy.with_rules(rule), contain_descendants=True, note="contains the workflow at the event")


_HANDLERS = {
    ActionKind.PERMISSION_RESTRICTION: _permission_restriction,
    ActionKind.POLICY_MODIFICATION: _policy_modification,
    ActionKind.INPUT_VALIDATION: _input_validation,
    ActionKind.OUTPUT_SANITIZATION: _output_sanitization,
    ActionKind.TOOL_ISOLATION: _tool_isolation,
    ActionKind.EXECUTION_CANCELLATION: _execution_cancellation,
    ActionKind.HUMAN_APPROVAL: _human_approval,
    ActionKind.RESOURCE_RESTRICTION: _resource_restriction,
    ActionKind.CREDENTIAL_ROTATION: _credential_rotation,
    ActionKind.WORKFLOW_CONTAINMENT: _workflow_containment,
}
