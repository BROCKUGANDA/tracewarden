"""Subscription lifecycle: a small, explicit state machine.

States
------
``trialing``  In the trial window. Moves to ``active`` on conversion (a paid
              invoice) or ``expired`` when the trial ends without conversion.
``active``    Paid and in good standing.
``past_due``  A renewal payment failed. Service continues while dunning runs;
              a successful retry returns to ``active``, exhausted dunning
              moves to ``canceled``.
``canceled``  Canceled. Service continues until ``current_period_end`` and then
              the subscription becomes ``expired`` (via :func:`expire_due`).
``expired``   Terminal: no service, no further transitions except re-subscribe
              (which creates a fresh subscription).

Every transition is validated against ``ALLOWED_TRANSITIONS`` so illegal moves
are a programming error, not silent data corruption.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from tracewarden_api.commercial.plans import (
    SubscriptionPlan,
    active_plan_row,
)
from tracewarden_api.models import Subscription
from tracewarden_api.problems import ProblemError

TRIALING = "trialing"
ACTIVE = "active"
PAST_DUE = "past_due"
CANCELED = "canceled"
EXPIRED = "expired"

STATUSES = (TRIALING, ACTIVE, PAST_DUE, CANCELED, EXPIRED)

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    TRIALING: frozenset({ACTIVE, PAST_DUE, CANCELED, EXPIRED}),
    ACTIVE: frozenset({PAST_DUE, CANCELED, EXPIRED}),
    PAST_DUE: frozenset({ACTIVE, CANCELED, EXPIRED}),
    CANCELED: frozenset({EXPIRED, ACTIVE}),  # ACTIVE only after an uncancel
    EXPIRED: frozenset(),  # terminal
}

DEFAULT_MAX_DUNNING_ATTEMPTS = 4


class InvalidTransition(ValueError):
    """Raised when a lifecycle move is not allowed from the current state."""

    def __init__(self, source: str, target: str) -> None:
        super().__init__(f"cannot move subscription from '{source}' to '{target}'")
        self.source = source
        self.target = target


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def add_months(moment: datetime, months: int) -> datetime:
    """Calendar-aware month arithmetic (Jan 31 + 1 month = Feb 28/29)."""
    month_index = moment.month - 1 + months
    year = moment.year + month_index // 12
    month = month_index % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def next_period_end(start: datetime, interval: str) -> datetime:
    if interval == "annual":
        return add_months(start, 12)
    return add_months(start, 1)


def transition(subscription: Subscription, target: str) -> None:
    """Validate and apply a state change (without touching timestamps)."""
    if target == subscription.status:
        return
    if target not in ALLOWED_TRANSITIONS.get(subscription.status, frozenset()):
        raise InvalidTransition(subscription.status, target)
    subscription.status = target


def get_subscription(session: Session, tenant_id: str) -> Subscription | None:
    return session.scalar(select(Subscription).where(Subscription.tenant_id == tenant_id))


def ensure_subscription(
    session: Session,
    tenant_id: str,
    *,
    default_slug: str = "research",
    now: datetime | None = None,
) -> Subscription:
    """Return the tenant's subscription, provisioning the default plan on first use."""
    existing = get_subscription(session, tenant_id)
    if existing is not None:
        return existing
    plan = active_plan_row(session, default_slug) or active_plan_row(session, "research")
    if plan is None:
        raise ProblemError(
            503,
            "plan-catalog-empty",
            "Service unavailable",
            detail="Plan catalog has not been seeded.",
        )
    return start_subscription(session, tenant_id=tenant_id, plan=plan, now=now or datetime.now(UTC))


def require_subscription(session: Session, tenant_id: str) -> Subscription:
    subscription = get_subscription(session, tenant_id)
    if subscription is None:
        raise ProblemError(
            404,
            "no-subscription",
            "Not Found",
            detail="This tenant has no subscription.",
        )
    return subscription


def is_trial_expired(subscription: Subscription, now: datetime) -> bool:
    return (
        subscription.status == TRIALING
        and subscription.trial_ends_at is not None
        and _utc(subscription.trial_ends_at) <= now
    )


def effective_status(subscription: Subscription, now: datetime) -> str:
    """Status as it should be read right now, accounting for elapsed time."""
    if is_trial_expired(subscription, now):
        return EXPIRED
    if subscription.status == CANCELED and _utc(subscription.current_period_end) <= now:
        return EXPIRED
    return subscription.status


def start_subscription(
    session: Session,
    *,
    tenant_id: str,
    plan: SubscriptionPlan,
    now: datetime,
    interval: str = "monthly",
    seats: int = 1,
    provider_customer_id: str | None = None,
    provider_subscription_id: str | None = None,
) -> Subscription:
    """Create the tenant's subscription, in ``trialing`` when the plan has a trial."""
    if get_subscription(session, tenant_id) is not None:
        raise ProblemError(
            409, "subscription-exists", "Conflict", detail="Tenant already has a subscription."
        )
    if interval not in ("monthly", "annual"):
        raise ProblemError(422, "invalid-interval", "Invalid interval", detail=interval)
    period_end = next_period_end(now, interval)
    trial_days = plan.trial_days
    subscription = Subscription(
        tenant_id=tenant_id,
        plan_slug=plan.slug,
        plan_version=plan.version,
        status=TRIALING if trial_days > 0 else ACTIVE,
        billing_interval=interval,
        seats=seats,
        trial_ends_at=(now + timedelta(days=trial_days)) if trial_days > 0 else None,
        current_period_start=now,
        current_period_end=period_end,
        provider_customer_id=provider_customer_id,
        provider_subscription_id=provider_subscription_id,
    )
    session.add(subscription)
    session.flush()
    return subscription


def change_plan(
    session: Session, subscription: Subscription, plan: SubscriptionPlan, now: datetime
) -> Subscription:
    """Switch plans. An expired subscription re-subscribes; others switch in place."""
    if subscription.status == EXPIRED:
        raise ProblemError(
            409,
            "subscription-expired",
            "Conflict",
            detail="Subscription has expired; start a new one.",
        )
    subscription.plan_slug = plan.slug
    subscription.plan_version = plan.version
    subscription.updated_at = now
    if subscription.status == TRIALING and plan.trial_days == 0:
        transition(subscription, ACTIVE)
        subscription.trial_ends_at = None
    return subscription


def resubscribe(
    session: Session,
    subscription: Subscription,
    plan: SubscriptionPlan,
    now: datetime,
    *,
    interval: str = "monthly",
    seats: int = 1,
) -> Subscription:
    """Reopen an expired subscription in place after a new checkout.

    ``expired`` is terminal for the state machine, so this deliberately resets
    the row instead of transitioning: a tenant has exactly one subscription
    row (unique ``tenant_id``), and a lapsed trial must be able to upgrade or
    pay rather than dead-end. No new trial is granted.
    """
    if subscription.status != EXPIRED:
        raise ProblemError(
            409, "not-expired", "Conflict", detail="Only an expired subscription is re-subscribed."
        )
    if interval not in ("monthly", "annual"):
        raise ProblemError(422, "invalid-interval", "Invalid interval", detail=interval)
    subscription.plan_slug = plan.slug
    subscription.plan_version = plan.version
    subscription.status = ACTIVE
    subscription.billing_interval = interval
    subscription.seats = seats
    subscription.trial_ends_at = None
    subscription.current_period_start = now
    subscription.current_period_end = next_period_end(now, interval)
    subscription.cancel_at_period_end = False
    subscription.canceled_at = None
    subscription.ended_at = None
    subscription.past_due_since = None
    subscription.dunning_attempts = 0
    subscription.updated_at = now
    return subscription


def mark_payment_succeeded(
    session: Session, subscription: Subscription, now: datetime
) -> Subscription:
    """A paid invoice: activate a trial, clear dunning, renew the period."""
    if subscription.status == TRIALING:
        transition(subscription, ACTIVE)
        subscription.trial_ends_at = None
    elif subscription.status == PAST_DUE:
        transition(subscription, ACTIVE)
        subscription.past_due_since = None
        subscription.dunning_attempts = 0
    elif subscription.status == CANCELED and subscription.cancel_at_period_end:
        # Paid through the end of the period; stays canceled until it expires.
        return subscription
    if subscription.status in (ACTIVE,):
        subscription.current_period_start = now
        subscription.current_period_end = next_period_end(now, subscription.billing_interval)
    return subscription


def mark_payment_failed(
    session: Session,
    subscription: Subscription,
    now: datetime,
    *,
    max_attempts: int = DEFAULT_MAX_DUNNING_ATTEMPTS,
) -> Subscription:
    """A failed renewal: enter dunning or, when exhausted, cancel."""
    if subscription.status == CANCELED:
        return subscription
    if subscription.status != PAST_DUE:
        transition(subscription, PAST_DUE)
        subscription.past_due_since = now
        subscription.dunning_attempts = 0
    subscription.dunning_attempts += 1
    if subscription.dunning_attempts >= max_attempts:
        transition(subscription, CANCELED)
        subscription.canceled_at = now
        subscription.ended_at = now
    return subscription


def cancel(
    subscription: Subscription,
    now: datetime,
    *,
    at_period_end: bool = True,
    immediate: bool = False,
) -> Subscription:
    """Cancel a subscription, at period end by default."""
    if subscription.status == EXPIRED:
        return subscription
    if immediate or not at_period_end:
        transition(subscription, CANCELED)
        subscription.canceled_at = now
        subscription.ended_at = now
        return subscription
    subscription.cancel_at_period_end = True
    subscription.canceled_at = now
    if subscription.status != CANCELED:
        transition(subscription, CANCELED)
    return subscription


def uncancel(subscription: Subscription, now: datetime) -> Subscription:
    if subscription.status != CANCELED or subscription.ended_at is not None:
        raise ProblemError(
            409, "not-uncancelable", "Conflict", detail="Subscription cannot be resumed."
        )
    transition(subscription, ACTIVE)
    subscription.cancel_at_period_end = False
    subscription.canceled_at = None
    subscription.updated_at = now
    return subscription


def expire_due(session: Session, now: datetime) -> list[Subscription]:
    """Apply time-based expiries: ended trials and canceled periods that lapsed.

    The time filters run in SQL so the sweep only loads rows that can actually
    expire, however many live trials the table holds. Returns the
    subscriptions that changed.
    """
    rows = session.scalars(
        select(Subscription).where(
            or_(
                and_(
                    Subscription.status == TRIALING,
                    Subscription.trial_ends_at.is_not(None),
                    Subscription.trial_ends_at <= now,
                ),
                and_(
                    Subscription.status == CANCELED,
                    Subscription.current_period_end <= now,
                ),
            )
        )
    ).all()
    changed: list[Subscription] = []
    for subscription in rows:
        if effective_status(subscription, now) == EXPIRED:
            transition(subscription, EXPIRED)
            subscription.ended_at = subscription.ended_at or now
            changed.append(subscription)
    if changed:
        session.flush()
    return changed


def current_plan(session: Session, subscription: Subscription) -> SubscriptionPlan:
    plan = active_plan_row(session, subscription.plan_slug)
    if plan is None:
        raise ProblemError(
            409,
            "plan-unavailable",
            "Conflict",
            detail=f"Plan '{subscription.plan_slug}' is not in the catalog.",
        )
    return plan


@dataclass(frozen=True)
class LifecycleSnapshot:
    status: str
    effective: str
    plan_slug: str
    period_start: datetime
    period_end: datetime
    cancel_at_period_end: bool
    dunning_attempts: int


def snapshot(subscription: Subscription, now: datetime) -> LifecycleSnapshot:
    return LifecycleSnapshot(
        status=subscription.status,
        effective=effective_status(subscription, now),
        plan_slug=subscription.plan_slug,
        period_start=_utc(subscription.current_period_start),
        period_end=_utc(subscription.current_period_end),
        cancel_at_period_end=subscription.cancel_at_period_end,
        dunning_attempts=subscription.dunning_attempts,
    )


__all__ = [
    "ACTIVE",
    "ALLOWED_TRANSITIONS",
    "CANCELED",
    "DEFAULT_MAX_DUNNING_ATTEMPTS",
    "EXPIRED",
    "InvalidTransition",
    "LifecycleSnapshot",
    "PAST_DUE",
    "STATUSES",
    "TRIALING",
    "add_months",
    "cancel",
    "change_plan",
    "current_plan",
    "effective_status",
    "ensure_subscription",
    "expire_due",
    "get_subscription",
    "is_trial_expired",
    "mark_payment_failed",
    "mark_payment_succeeded",
    "next_period_end",
    "require_subscription",
    "resubscribe",
    "snapshot",
    "start_subscription",
    "transition",
    "uncancel",
]
