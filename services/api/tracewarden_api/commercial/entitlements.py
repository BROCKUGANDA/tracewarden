"""Entitlement and quota enforcement for the current tenant.

The check reads the tenant's live subscription, resolves the plan version it
was sold under, and compares metered usage in the current billing period with
the plan's quota. Over-quota requests are rejected with a 402-style problem
document that carries the upgrade path in its body and headers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tracewarden_api.commercial.plans import (
    QUOTA_METRICS,
    QUOTA_TO_USAGE_METRIC,
    SubscriptionPlan,
    plan_row_for_subscription,
)
from tracewarden_api.commercial.subscriptions import ensure_subscription
from tracewarden_api.deps import Principal, get_db, get_principal
from tracewarden_api.models import Subscription, UsageRecord
from tracewarden_api.problems import ProblemError

# Statuses that may use the service at all. past_due keeps service during dunning.
SERVICE_STATUSES = frozenset({"trialing", "active", "past_due"})


@dataclass(frozen=True)
class EntitlementContext:
    """The tenant's plan, the caller's role, and metered usage for the period.

    The plan defines the baseline; ``role_adjustments`` on the plan version can
    widen or narrow it per role. Usage is always tenant-wide - only the limit
    and feature set the caller is checked against are role-aware.
    """

    tenant_id: str
    subscription: Subscription
    plan: SubscriptionPlan
    role_slug: str
    period_start: datetime
    period_end: datetime
    usage: dict[str, int]

    def role_adjustment(self) -> dict:
        return (self.plan.role_adjustments or {}).get(self.role_slug) or {}

    def features(self) -> list[str]:
        base = list(self.plan.entitlements.get("features") or [])
        adjustment = self.role_adjustment()
        removed = set(adjustment.get("features_remove") or [])
        features = [f for f in base if f not in removed]
        for feature in adjustment.get("features_add") or []:
            if feature not in features:
                features.append(feature)
        return features

    def quota_limit(self, metric: str) -> int | None:
        """The caller's effective limit: a role override wins over the plan."""
        override = (self.role_adjustment().get("quotas") or {}).get(metric, _UNSET)
        if override is not _UNSET:
            return override
        return self.plan.quotas.get(metric)

    def has_role_override(self, metric: str) -> bool:
        return metric in (self.role_adjustment().get("quotas") or {})

    def remaining(self, metric: str) -> int | None:
        limit = self.quota_limit(metric)
        if limit is None:
            return None
        return max(limit - self.usage.get(metric, 0), 0)

    def has_feature(self, feature: str) -> bool:
        return feature in self.features()


_UNSET = object()


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def period_usage(
    session: Session,
    *,
    tenant_id: str,
    period_start: datetime,
    period_end: datetime,
) -> dict[str, int]:
    """Quota-metric usage in a billing period, keyed by quota metric name."""
    rows = session.execute(
        select(UsageRecord.metric, func.sum(UsageRecord.quantity))
        .where(
            UsageRecord.tenant_id == tenant_id,
            UsageRecord.occurred_at >= period_start,
            UsageRecord.occurred_at < period_end,
        )
        .group_by(UsageRecord.metric)
    ).all()
    totals = {metric: int(quantity or 0) for metric, quantity in rows}
    usage: dict[str, int] = {}
    for quota_metric in QUOTA_METRICS:
        usage[quota_metric] = totals.get(QUOTA_TO_USAGE_METRIC[quota_metric], 0)
    return usage


def build_context(
    session: Session,
    tenant_id: str,
    *,
    role_slug: str = "owner",
    default_plan_slug: str = "research",
) -> EntitlementContext:
    subscription = ensure_subscription(session, tenant_id, default_slug=default_plan_slug)
    # A request can build the context more than once (quota + feature
    # dependencies); the plan row is immutable per (slug, version), so cache it
    # on the session rather than re-querying it.
    plan_cache: dict[tuple[str, int], SubscriptionPlan | None] = session.info.setdefault(
        "tw_plan_cache", {}
    )
    cache_key = (subscription.plan_slug, subscription.plan_version)
    if cache_key in plan_cache:
        plan = plan_cache[cache_key]
    else:
        plan = plan_row_for_subscription(session, subscription.plan_slug, subscription.plan_version)
        plan_cache[cache_key] = plan
    if plan is None:
        raise ProblemError(
            402,
            "plan-unavailable",
            "Subscription plan unavailable",
            detail=f"Plan '{subscription.plan_slug}' is not in the catalog.",
            extra={"upgrade_url": "/billing/plans", "action": "resubscribe"},
        )
    start = _as_utc(subscription.current_period_start)
    end = _as_utc(subscription.current_period_end)
    return EntitlementContext(
        tenant_id=tenant_id,
        subscription=subscription,
        plan=plan,
        role_slug=role_slug,
        period_start=start,
        period_end=end,
        usage=period_usage(session, tenant_id=tenant_id, period_start=start, period_end=end),
    )


def get_entitlements(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_db),
) -> EntitlementContext:
    """FastAPI dependency: the tenant's plan, the caller's role and usage."""
    return build_context(session, principal.tenant_id, role_slug=principal.role_slug)


def require_service(ctx: EntitlementContext) -> None:
    status = ctx.subscription.status
    if status not in SERVICE_STATUSES:
        raise ProblemError(
            402,
            "subscription-inactive",
            "Subscription inactive",
            detail=f"Subscription is '{status}'. Reactivate it to continue.",
            extra={
                "subscription_status": status,
                "upgrade_url": "/billing/plans",
                "action": "reactivate",
            },
        )


def require_quota(ctx: EntitlementContext, metric: str, quantity: int = 1) -> None:
    """Reject when ``quantity`` more of ``metric`` would exceed the caller's quota.

    A plan with ``overage_allowed`` and a metered price for the metric passes;
    the unit is then billed as overage at invoice time. A role-specific quota
    override is an absolute cap for that role, so overage does not apply to it.
    """
    require_service(ctx)
    limit = ctx.quota_limit(metric)
    if limit is None:
        return
    used = ctx.usage.get(metric, 0)
    if used + quantity <= limit:
        return
    overage_price = (ctx.plan.metered_overage or {}).get(metric)
    if (
        not ctx.has_role_override(metric)
        and ctx.plan.overage_allowed
        and overage_price is not None
    ):
        return
    remaining = max(limit - used, 0)
    raise ProblemError(
        402,
        "quota-exceeded",
        "Plan quota exceeded",
        detail=(
            f"The '{metric}' quota of {limit} for plan '{ctx.plan.slug}' is exhausted "
            f"({used} used, {remaining} remaining this period)."
        ),
        extra={
            "metric": metric,
            "limit": limit,
            "used": used,
            "remaining": remaining,
            "requested": quantity,
            "period_start": ctx.period_start.isoformat(),
            "period_end": ctx.period_end.isoformat(),
            "plan": ctx.plan.slug,
            "upgrade_url": "/billing/plans",
            "action": "upgrade",
        },
    )


def require_feature(ctx: EntitlementContext, feature: str) -> None:
    require_service(ctx)
    if not ctx.has_feature(feature):
        raise ProblemError(
            402,
            "feature-not-entitled",
            "Plan upgrade required",
            detail=f"Plan '{ctx.plan.slug}' does not include '{feature}'.",
            extra={
                "feature": feature,
                "plan": ctx.plan.slug,
                "upgrade_url": "/billing/plans",
                "action": "upgrade",
            },
        )


def quota_dependency(metric: str):
    """Build a FastAPI dependency enforcing one quota metric on a route."""

    def dependency(ctx: EntitlementContext = Depends(get_entitlements)) -> EntitlementContext:
        require_quota(ctx, metric)
        return ctx

    return dependency


def feature_dependency(feature: str):
    """Build a FastAPI dependency enforcing one plan feature on a route."""

    def dependency(ctx: EntitlementContext = Depends(get_entitlements)) -> EntitlementContext:
        require_feature(ctx, feature)
        return ctx

    return dependency


def entitlement_headers(ctx: EntitlementContext, metric: str | None = None) -> dict[str, str]:
    """Response headers advertising plan limits, for the quota-bearing routes."""
    headers = {"X-Plan": ctx.plan.slug, "X-Role": ctx.role_slug}
    if metric is not None:
        limit = ctx.quota_limit(metric)
        headers["X-Quota-Metric"] = metric
        headers["X-Quota-Limit"] = "unlimited" if limit is None else str(limit)
        headers["X-Quota-Used"] = str(ctx.usage.get(metric, 0))
        remaining = ctx.remaining(metric)
        headers["X-Quota-Remaining"] = "unlimited" if remaining is None else str(remaining)
    return headers


__all__ = [
    "EntitlementContext",
    "SERVICE_STATUSES",
    "build_context",
    "entitlement_headers",
    "feature_dependency",
    "get_entitlements",
    "period_usage",
    "quota_dependency",
    "require_feature",
    "require_quota",
    "require_service",
]
