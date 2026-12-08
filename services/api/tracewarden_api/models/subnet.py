"""Subnet-side entities: miners, validators, challenges, benchmarks, scores."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from tracewarden_api.db import Base
from tracewarden_api.models.base import IdMixin, TenantScopedMixin, TimestampMixin


class MinerIdentity(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "miner_identities"
    __table_args__ = (
        UniqueConstraint("tenant_id", "hotkey", name="uq_miner_identities_tenant_hotkey"),
    )

    hotkey: Mapped[str] = mapped_column(String(128), nullable=False)
    coldkey: Mapped[str | None] = mapped_column(String(128), nullable=True)
    netuid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MinerEndpoint(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "miner_endpoints"

    miner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("miner_identities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    protocol: Mapped[str] = mapped_column(String(32), nullable=False, default="https")
    is_healthy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ValidatorIdentity(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "validator_identities"
    __table_args__ = (
        UniqueConstraint("tenant_id", "hotkey", name="uq_validator_identities_tenant_hotkey"),
    )

    hotkey: Mapped[str] = mapped_column(String(128), nullable=False)
    netuid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stake: Mapped[float | None] = mapped_column(Float, nullable=True)


class Challenge(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "challenges"
    __table_args__ = (UniqueConstraint("tenant_id", "challenge_ref", name="uq_challenges_tenant_ref"),)

    challenge_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    trace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("traces.id", ondelete="SET NULL"), nullable=True, index=True
    )
    benchmark_version_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("benchmark_versions.id", ondelete="SET NULL"), nullable=True
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class BenchmarkDataset(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "benchmark_datasets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug", name="uq_benchmark_datasets_tenant_slug"),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(String(80), nullable=False, default="synthetic")


class BenchmarkVersion(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "benchmark_versions"
    __table_args__ = (
        UniqueConstraint("dataset_id", "version", name="uq_benchmark_versions_dataset_version"),
    )

    dataset_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("benchmark_datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    case_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class GroundTruthLabel(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "ground_truth_labels"

    benchmark_version_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("benchmark_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    trace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("traces.id", ondelete="SET NULL"), nullable=True, index=True
    )
    case_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    expected_verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    expected_category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    expected_severity: Mapped[str | None] = mapped_column(String(32), nullable=True)
    evidence_event_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
