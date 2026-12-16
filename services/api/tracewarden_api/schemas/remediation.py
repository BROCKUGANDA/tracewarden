"""Remediation plan, replay and verification schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from tracewarden_api.schemas.common import TimestampedModel

PlanStatus = Literal["proposed", "approved", "executing", "blocked", "done"]
#: ``passed``/``failed`` are engine-computed (Step 3.2); the rest are legacy
#: lifecycle values kept readable for historical rows.
ReplayStatus = Literal["pending", "running", "completed", "failed", "passed"]
VerificationStatus = Literal[
    "pending", "verified", "partially_verified", "contradicted", "unsupported"
]


class RemediationPlanCreate(BaseModel):
    title: str = Field(min_length=1, max_length=256)
    finding_id: str | None = None
    incident_id: str | None = None
    status: PlanStatus = "proposed"
    priority: int = Field(default=3, ge=1, le=5)
    steps: list[Any] = Field(default_factory=list)
    detail: dict[str, Any] = Field(default_factory=dict)
    due_at: datetime | None = None


class RemediationPlanOut(TimestampedModel):
    finding_id: str | None
    incident_id: str | None
    title: str
    status: str
    priority: int
    steps: list[Any]
    detail: dict[str, Any]
    owner_user_id: str | None
    due_at: datetime | None
    completed_at: datetime | None


class ReplayRecordCreate(BaseModel):
    """Replay request: the engine computes the outcome; callers cannot set it."""

    model_config = ConfigDict(extra="forbid")

    finding_id: str | None = None
    incident_id: str | None = None
    plan_id: str | None = None
    policy_version: str | None = None
    #: Sandbox remediation actions, e.g. {"kind": "tool_isolation", "tools": ["shell"]}.
    #: When omitted, actions are taken from the referenced remediation plan.
    actions: list[dict[str, Any]] = Field(default_factory=list)
    detail: dict[str, Any] = Field(default_factory=dict)


class ReplayRecordOut(TimestampedModel):
    finding_id: str | None
    incident_id: str | None
    status: str
    detail: dict[str, Any]


class VerificationRecordCreate(BaseModel):
    finding_id: str | None = None
    incident_id: str | None = None
    status: VerificationStatus = "pending"
    detail: dict[str, Any] = Field(default_factory=dict)


class VerificationRecordOut(TimestampedModel):
    finding_id: str | None
    incident_id: str | None
    status: str
    detail: dict[str, Any]
