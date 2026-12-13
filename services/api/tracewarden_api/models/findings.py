"""Findings, evidence, remediation and replay."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from tracewarden_api.db import Base
from tracewarden_api.models.base import IdMixin, TenantScopedMixin, TimestampMixin


class FindingRecord(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint("tenant_id", "finding_ref", name="uq_findings_tenant_ref"),
        Index("ix_findings_tenant_severity", "tenant_id", "severity"),
    )

    finding_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    trace_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("traces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("analysis_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    miner_response_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("miner_responses.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    policy_reference: Mapped[str | None] = mapped_column(String(256), nullable=True)
    recommended_action: Mapped[str | None] = mapped_column(Text, nullable=True)


class EvidenceReference(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "evidence_references"
    __table_args__ = (
        UniqueConstraint(
            "finding_id", "event_id", "relationship", name="uq_evidence_finding_event_rel"
        ),
    )

    finding_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("findings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    relationship: Mapped[str] = mapped_column(String(80), nullable=False)
    supporting: Mapped[bool] = mapped_column(default=True, nullable=False)
    resolved: Mapped[bool] = mapped_column(default=False, nullable=False)


class RemediationPlan(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "remediation_plans"

    finding_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("findings.id", ondelete="CASCADE"), nullable=True, index=True
    )
    incident_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="proposed")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    steps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    detail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReplayRecord(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """A replay run against a trace or plan, kept for the remediation lab."""

    __tablename__ = "replay_records"

    finding_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("findings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    incident_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    detail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class VerificationRecord(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """A verification pass over a finding or incident."""

    __tablename__ = "verification_records"

    finding_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("findings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    incident_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    detail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class ReplayExecution(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "replay_executions"

    trace_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("traces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("analysis_tasks.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    deterministic: Mapped[bool] = mapped_column(default=True, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
