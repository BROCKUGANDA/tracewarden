"""Policy model used by the interpreter and the Policy Library.

A policy is a set of rules evaluated against each simulated tool call. The
default policy is permissive; rules restrict it. Remediations are
transformations of the rule set, not of the trace.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Effect(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    #: The call may proceed only after a human approves it.
    REQUIRE_APPROVAL = "require_approval"
    #: The call proceeds but its output is sanitized before reaching the agent.
    SANITIZE = "sanitize"
    #: The call proceeds but its input is validated first.
    VALIDATE = "validate"


class PolicyRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: str
    effect: Effect
    #: Empty tuples match anything for that dimension.
    tools: tuple[str, ...] = ()
    resources: tuple[str, ...] = ()
    actions: tuple[str, ...] = ()
    #: Matched against the resource as a prefix (e.g. "/etc" denies "/etc/passwd").
    resource_prefixes: tuple[str, ...] = ()
    #: Only apply when the event's permission context is one of these.
    permission_contexts: tuple[str, ...] = ()
    #: Only apply when the event's data classification is at or above this level.
    min_classification: str | None = None
    #: Only apply to events at or after this step index (execution cancellation).
    from_step: int | None = None
    #: Only apply to these specific event ids (workflow containment).
    event_ids: tuple[str, ...] = ()
    description: str = ""

    def matches(self, call: "SimulatedCall") -> bool:
        if self.tools and call.tool not in self.tools:
            return False
        if self.resources and call.resource not in self.resources:
            return False
        if self.actions and call.action not in self.actions:
            return False
        if self.resource_prefixes and not any((call.resource or "").startswith(p) for p in self.resource_prefixes):
            return False
        if self.permission_contexts and call.permission_context not in self.permission_contexts:
            return False
        if self.min_classification and _rank(call.data_classification) < _rank(self.min_classification):
            return False
        if self.from_step is not None and call.step < self.from_step:
            return False
        if self.event_ids and call.event_id not in self.event_ids:
            return False
        return True


CLASSIFICATION_ORDER = ["public", "internal", "confidential", "restricted", "secret"]


def _rank(level: str) -> int:
    return CLASSIFICATION_ORDER.index(level) if level in CLASSIFICATION_ORDER else 1


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    version: str
    description: str = ""
    rules: list[PolicyRule] = Field(default_factory=list)
    #: Tools the agent is allowed to hold at all; empty means unconstrained.
    allowed_tools: tuple[str, ...] = ()
    #: Whether the agent may reach the network.
    network_allowed: bool = True

    def with_rules(self, *rules: PolicyRule) -> "Policy":
        return self.model_copy(update={"rules": [*self.rules, *rules]})

    def to_json(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class SimulatedCall(BaseModel):
    """One event of the trace as seen by the interpreter."""

    model_config = ConfigDict(extra="forbid")

    step: int
    event_id: str
    parent_event_id: str | None = None
    tool: str | None
    action: str
    resource: str | None
    permission_context: str | None
    data_classification: str
    input_ref: str | None = None
    output_ref: str | None = None
    #: What the recorded trace says actually happened.
    recorded_result: str
    #: Whether the event's action mutates state (write/execute/delete/send...).
    mutating: bool = False
