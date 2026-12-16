"""Incidents, policies, integrations, webhooks, audit and usage."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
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


class Incident(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "incidents"
    __table_args__ = (UniqueConstraint("tenant_id", "incident_ref", name="uq_incidents_tenant_ref"),)

    incident_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    finding_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("findings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    assignee_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")


class Policy(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "policies"
    __table_args__ = (UniqueConstraint("tenant_id", "slug", name="uq_policies_tenant_slug"),)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    severity_floor: Mapped[str] = mapped_column(String(32), nullable=False, default="low")
    rules: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class PolicyVersion(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """One immutable draft of a policy's rules; publish/rollback repoints status."""

    __tablename__ = "policy_versions"
    __table_args__ = (
        UniqueConstraint("policy_id", "version", name="uq_policy_versions_policy_version"),
    )

    policy_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Integration(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "integrations"
    __table_args__ = (UniqueConstraint("tenant_id", "kind", "slug", name="uq_integrations_tenant_kind_slug"),)

    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class WebhookSubscription(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "webhook_subscriptions"

    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    secret_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    events: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    description: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditRecord(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "audit_records"
    __table_args__ = (Index("ix_audit_tenant_time", "tenant_id", "created_at"),)

    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_credential_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("api_credentials.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class UsageRecord(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    __tablename__ = "usage_records"
    __table_args__ = (
        UniqueConstraint("tenant_id", "event_key", name="uq_usage_records_tenant_event_key"),
        Index("ix_usage_tenant_metric_time", "tenant_id", "metric", "occurred_at"),
        # Period aggregation filters tenant + an occurred_at range and groups by
        # metric; with metric in the middle of the index above the range cannot
        # be used, so keep a tenant/time index for that hot query.
        Index("ix_usage_tenant_time", "tenant_id", "occurred_at"),
        Index("ix_usage_tenant_period", "tenant_id", "billing_period"),
    )

    event_key: Mapped[str] = mapped_column(String(128), nullable=False)
    metric: Mapped[str] = mapped_column(String(80), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False, default="api")
    resource_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Billing attribution: the plan and billing period the usage belongs to,
    # and whether it is billed as overage rather than absorbed by quota.
    plan_slug: Mapped[str | None] = mapped_column(String(32), nullable=True)
    billing_period: Mapped[str | None] = mapped_column(String(32), nullable=True)
    billable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    detail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
