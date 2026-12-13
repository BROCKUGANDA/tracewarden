"""Remediation plan, replay and verification schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from tracewarden_api.schemas.common import TimestampedModel

PlanStatus = Literal["proposed", "approved", "executing", "blocked", "done"]
ReplayStatus = Literal["pending", "running", "completed", "failed"]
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
    finding_id: str | None = None
    incident_id: str | None = None
    status: ReplayStatus = "pending"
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
