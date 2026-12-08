"""Route-level enforcement of plan quotas and entitlements.

These helpers are the enforcement hook used by the product routers
(trace ingestion, analysis, exports). They resolve the tenant's subscription
(provisioning the default plan on first use) and then apply the entitlement
check from :mod:`tracewarden_api.commercial.entitlements`.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from tracewarden_api.commercial.entitlements import (
    EntitlementContext,
    build_context,
    require_feature,
    require_quota,
)
from tracewarden_api.commercial.subscriptions import (
    effective_status,
    ensure_subscription,
    get_subscription,
)
from tracewarden_api.config import Settings


def tenant_context(
    session: Session, tenant_id: str, settings: Settings | None = None
) -> EntitlementContext:
    """Ensure the tenant has a subscription, then build its entitlement context."""
    slug = settings.default_plan_slug if settings is not None else "research"
    ensure_subscription(session, tenant_id, default_slug=slug)
    session.flush()
    return build_context(session, tenant_id)


def enforce_quota(
    session: Session, tenant_id: str, metric: str, *, settings: Settings | None = None
) -> EntitlementContext:
    ctx = tenant_context(session, tenant_id, settings)
    require_quota(ctx, metric)
    return ctx


def enforce_feature(
    session: Session, tenant_id: str, feature: str, *, settings: Settings | None = None
) -> EntitlementContext:
    ctx = tenant_context(session, tenant_id, settings)
    require_feature(ctx, feature)
    return ctx


def service_status(session: Session, tenant_id: str) -> str | None:
    subscription = get_subscription(session, tenant_id)
    if subscription is None:
        return None
    return effective_status(subscription, datetime.now(UTC))


__all__ = ["enforce_feature", "enforce_quota", "service_status", "tenant_context"]
