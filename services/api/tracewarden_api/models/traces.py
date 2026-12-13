"""Trace ingestion, analysis tasks and miner responses."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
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


class TraceRecord(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "traces"
    __table_args__ = (
        UniqueConstraint("tenant_id", "trace_id", name="uq_traces_tenant_trace_id"),
        Index("ix_traces_tenant_submitted", "tenant_id", "submitted_at"),
    )

    trace_id: Mapped[str] = mapped_column(String(128), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False)
    source_system: Mapped[str] = mapped_column(String(128), nullable=False)
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    environment_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("environments.id", ondelete="SET NULL"), nullable=True
    )
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    event_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)


class TraceIngestionIdempotency(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "trace_ingestion_idempotency"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_trace_ingestion_idempotency_tenant_key"
        ),
        CheckConstraint(
            "status IN ('pending', 'completed', 'failed')",
            name="ck_trace_ingestion_idempotency_status",
        ),
        Index("ix_trace_ingestion_idempotency_trace_record_id", "trace_record_id"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    lease_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(256), nullable=True)
    trace_record_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("traces.id", ondelete="CASCADE"), nullable=True
    )
    normalization_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class TraceEventRecord(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "trace_events"
    __table_args__ = (
        UniqueConstraint("trace_record_id", "event_id", name="uq_trace_events_trace_event"),
        Index("ix_trace_events_tenant_trace", "tenant_id", "trace_record_id"),
    )

    trace_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("traces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    parent_event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor: Mapped[str] = mapped_column(String(256), nullable=False)
    action: Mapped[str] = mapped_column(String(256), nullable=False)
    tool: Mapped[str | None] = mapped_column(String(256), nullable=True)
    resource: Mapped[str | None] = mapped_column(String(512), nullable=True)
    permission_context: Mapped[str | None] = mapped_column(String(512), nullable=True)
    execution_result: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    source_system: Mapped[str] = mapped_column(String(128), nullable=False)
    integrity_hash: Mapped[str | None] = mapped_column(String(256), nullable=True)
    data_classification: Mapped[str] = mapped_column(String(64), nullable=False, default="internal")
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)


class MinerResponseRecord(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "miner_responses"
    __table_args__ = (
        UniqueConstraint("tenant_id", "response_id", name="uq_miner_responses_tenant_response"),
    )

    response_id: Mapped[str] = mapped_column(String(128), nullable=False)
    challenge_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("challenges.id", ondelete="SET NULL"), nullable=True, index=True
    )
    miner_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("miner_identities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    hotkey: Mapped[str] = mapped_column(String(128), nullable=False)
    protocol_version: Mapped[str] = mapped_column(String(32), nullable=False)
    responded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    overall_confidence: Mapped[float] = mapped_column(nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)


class AnalysisTask(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "analysis_tasks"

    trace_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("traces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    miner_response_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("miner_responses.id", ondelete="SET NULL"), nullable=True
    )
    backend: Mapped[str] = mapped_column(String(64), nullable=False, default="local-core")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    requested_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
