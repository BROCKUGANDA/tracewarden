"""Commercial platform: plans, subscriptions, invoices, payments and webhook delivery."""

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


class SubscriptionPlan(IdMixin, TimestampMixin, Base):
    """A versioned plan definition loaded from the plan catalog (config/plans.yaml)."""

    __tablename__ = "subscription_plans"
    __table_args__ = (
        UniqueConstraint("slug", "version", name="uq_subscription_plans_slug_plan_version"),
    )

    slug: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    tier: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    catalog_version: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    price_monthly: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    price_annual: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trial_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overage_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # {"analyses": 25000|null, "ingestions": ..., "exports": ..., "retention_days": ..., "seats": ...}
    quotas: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # {"analyses": 1, ...} price per overage unit, in minor currency units.
    metered_overage: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # {"features": [...], "support_level": "...", "sla_uptime": 0.99}
    entitlements: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # {"<role>": {"features_add": [...], "features_remove": [...], "quotas": {...}}}
    role_adjustments: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class Subscription(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """A tenant's subscription. Status follows the lifecycle state machine.

    Lifecycle: trialing -> active -> past_due -> (active | canceled | expired).
    `canceled` keeps service until `current_period_end`; then it becomes `expired`.
    """

    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_subscriptions_tenant"),
        Index("ix_subscriptions_tenant_status", "tenant_id", "status"),
    )

    plan_slug: Mapped[str] = mapped_column(String(32), nullable=False)
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="trialing")
    billing_interval: Mapped[str] = mapped_column(String(16), nullable=False, default="monthly")
    seats: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    past_due_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dunning_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    provider_customer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider_subscription_id: Mapped[str | None] = mapped_column(String(128), nullable=True)


class Invoice(IdMixin, TimestampMixin, TenantScopedMixin, Base):

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("tenant_id", "invoice_number", name="uq_invoices_tenant_number"),
        Index("ix_invoices_tenant_status", "tenant_id", "status"),
    )

    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    subscription_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True
    )
    plan_slug: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    subtotal: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overage_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    line_items: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    provider_invoice_id: Mapped[str | None] = mapped_column(String(128), nullable=True)


class PaymentTransaction(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """A payment attempt against an invoice, recorded by the payment provider adapter."""

    __tablename__ = "payment_transactions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "provider_ref", name="uq_payment_transactions_provider_ref"),
        Index("ix_payment_transactions_invoice", "invoice_id"),
    )

    invoice_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    provider_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="payment")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="succeeded")
    amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    failure_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class WebhookEvent(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """An emitted event from the catalog, waiting for or done with delivery."""

    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "event_key", name="uq_webhook_events_tenant_event_key"),
        Index("ix_webhook_events_tenant_type", "tenant_id", "event_type"),
    )

    event_key: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    resource_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class WebhookEndpoint(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """A subscription endpoint with a rotatable signing secret."""

    __tablename__ = "webhook_endpoints"

    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    description: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    events: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    secret_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    secret_prefix: Mapped[str] = mapped_column(String(32), nullable=False)
    # Authenticated ciphertext for asynchronous delivery workers; the API only
    # returns the plaintext at creation/rotation time and stores a separate hash.
    secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    secret_rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookDelivery(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """One delivery attempt-set of an event to an endpoint (history + dead letter)."""

    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "endpoint_id", "event_id", name="uq_webhook_deliveries_endpoint_event"
        ),
        Index("ix_webhook_deliveries_tenant_status", "tenant_id", "status"),
    )

    endpoint_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("webhook_events.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(512), nullable=True)
    dead_lettered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookDeliveryAttempt(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """The record of a single HTTP attempt: what was sent and what came back."""

    __tablename__ = "webhook_delivery_attempts"
    __table_args__ = (Index("ix_webhook_attempts_delivery", "delivery_id", "created_at"),)

    delivery_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("webhook_deliveries.id", ondelete="CASCADE"), nullable=False
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error: Mapped[str | None] = mapped_column(String(512), nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    request_signature: Mapped[str | None] = mapped_column(String(128), nullable=True)


__all__ = [
    "Invoice",
    "PaymentTransaction",
    "Subscription",
    "SubscriptionPlan",
    "WebhookDelivery",
    "WebhookDeliveryAttempt",
    "WebhookEndpoint",
    "WebhookEvent",
]
