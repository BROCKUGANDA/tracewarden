"""Evaluation results, score history and weight submissions."""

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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from tracewarden_api.db import Base
from tracewarden_api.models.base import IdMixin, TenantScopedMixin, TimestampMixin


class EvaluationResult(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "evaluation_results"

    analysis_task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("analysis_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    miner_response_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("miner_responses.id", ondelete="SET NULL"), nullable=True
    )
    miner_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("miner_identities.id", ondelete="SET NULL"), nullable=True
    )
    benchmark_version_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("benchmark_versions.id", ondelete="SET NULL"), nullable=True
    )
    evidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    detection_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    calibration_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    false_positive_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    latency_reliability: Mapped[float | None] = mapped_column(Float, nullable=True)
    composite: Mapped[float] = mapped_column(Float, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class MinerScoreHistory(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "miner_score_histories"
    __table_args__ = (Index("ix_score_history_miner_time", "miner_id", "recorded_at"),)

    miner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("miner_identities.id", ondelete="CASCADE"), nullable=False
    )
    evaluation_result_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("evaluation_results.id", ondelete="SET NULL"), nullable=True
    )
    score: Mapped[float] = mapped_column(Float, nullable=False)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WeightSubmissionRecord(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "weight_submission_records"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "netuid", "epoch", name="uq_weight_submission_tenant_netuid_epoch"
        ),
    )

    validator_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("validator_identities.id", ondelete="SET NULL"), nullable=True
    )
    netuid: Mapped[int] = mapped_column(Integer, nullable=False)
    epoch: Mapped[int] = mapped_column(Integer, nullable=False)
    weights: Mapped[dict] = mapped_column(JSON, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    chain_extrinsic: Mapped[str | None] = mapped_column(String(256), nullable=True)
