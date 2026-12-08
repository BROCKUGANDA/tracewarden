"""Subscription lifecycle state machine: trials, renewals, dunning, expiry.

These are unit tests against the ORM object, so they run on the app's session
without HTTP overhead; the guards are the point.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tracewarden_api.commercial import subscriptions
from tracewarden_api.commercial.plans import active_plan_row
from tracewarden_api.models import Subscription

NOW = datetime(2026, 3, 15, 12, 0, tzinfo=UTC)


def _aware(value: datetime) -> datetime:
    """SQLite drops tzinfo; compare in UTC regardless of backend."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _plan(app, slug: str):
    with app.state.session_factory() as session:
        return active_plan_row(session, slug)


def _start(app, tenants, slug: str = "developer", *, now: datetime = NOW) -> str:
    factory = app.state.session_factory
    tenant_id = tenants["alpha"].org.id
    with factory() as session:
        plan = active_plan_row(session, slug)
        assert plan is not None
        subscription = subscriptions.start_subscription(
            session, tenant_id=tenant_id, plan=plan, now=now
        )
        session.commit()
        return subscription.id


def _load(app, subscription_id: str) -> Subscription:
    factory = app.state.session_factory
    with factory() as session:
        return session.get(Subscription, subscription_id)


def _update(app, subscription_id: str, fn) -> Subscription:
    factory = app.state.session_factory
    with factory() as session:
        subscription = session.get(Subscription, subscription_id)
        assert subscription is not None
        fn(subscription, session)
        session.commit()
        session.refresh(subscription)
        return subscription


def test_new_subscription_starts_in_trial(app, tenants):
    sid = _start(app, tenants, "developer")
    sub = _load(app, sid)
    assert sub.status == subscriptions.TRIALING
    assert sub.trial_ends_at is not None
    assert (_aware(sub.trial_ends_at) - NOW).days == 14


def test_paid_plan_without_trial_starts_active(app, tenants):
    # Change the catalog in the DB so the plan has no trial.
    factory = app.state.session_factory
    with factory() as session:
        plan = active_plan_row(session, "research")
        plan.trial_days = 0
        session.commit()
    sid = _start(app, tenants, "research")
    assert _load(app, sid).status == subscriptions.ACTIVE


def test_trial_expiry_is_time_based(app, tenants):
    sid = _start(app, tenants, "developer")
    sub = _load(app, sid)
    assert subscriptions.effective_status(sub, NOW + timedelta(days=1)) == subscriptions.TRIALING
    assert subscriptions.effective_status(sub, NOW + timedelta(days=15)) == subscriptions.EXPIRED

    changed = _update(
        app,
        sid,
        lambda s, session: subscriptions.expire_due(session, NOW + timedelta(days=15)),
    )
    _ = changed
    assert _load(app, sid).status == subscriptions.EXPIRED


def test_successful_payment_activates_and_renews(app, tenants):
    sid = _start(app, tenants, "developer")

    def pay(sub: Subscription, _session) -> None:
        subscriptions.mark_payment_succeeded(_session, sub, NOW + timedelta(days=2))

    sub = _update(app, sid, pay)
    assert sub.status == subscriptions.ACTIVE
    assert sub.trial_ends_at is None
    assert _aware(sub.current_period_start) == NOW + timedelta(days=2)
    # Monthly renewal: one calendar month later.
    assert _aware(sub.current_period_end) == datetime(2026, 4, 17, 12, 0, tzinfo=UTC)


def test_payment_failure_enters_dunning_then_cancels(app, tenants):
    sid = _start(app, tenants, "developer")
    _update(
        app,
        sid,
        lambda s, session: subscriptions.mark_payment_succeeded(session, s, NOW),
    )

    def fail_once(sub: Subscription, session) -> None:
        subscriptions.mark_payment_failed(session, sub, NOW + timedelta(days=30))

    sub = _update(app, sid, fail_once)
    assert sub.status == subscriptions.PAST_DUE
    assert sub.dunning_attempts == 1
    assert sub.past_due_since is not None

    # Dunning retries up to the maximum, then the subscription is canceled.
    def fail_rest(sub: Subscription, session) -> None:
        for _ in range(subscriptions.DEFAULT_MAX_DUNNING_ATTEMPTS):
            subscriptions.mark_payment_failed(session, sub, NOW + timedelta(days=31))

    sub = _update(app, sid, fail_rest)
    assert sub.status == subscriptions.CANCELED
    assert sub.ended_at is not None


def test_payment_recovery_clears_dunning(app, tenants):
    sid = _start(app, tenants, "developer")
    _update(
        app, sid, lambda s, session: subscriptions.mark_payment_succeeded(session, s, NOW)
    )
    _update(
        app,
        sid,
        lambda s, session: subscriptions.mark_payment_failed(
            session, s, NOW + timedelta(days=30)
        ),
    )

    def recover(sub: Subscription, session) -> None:
        subscriptions.mark_payment_succeeded(session, sub, NOW + timedelta(days=31))

    sub = _update(app, sid, recover)
    assert sub.status == subscriptions.ACTIVE
    assert sub.dunning_attempts == 0
    assert sub.past_due_since is None


def test_cancel_at_period_end_then_expire(app, tenants):
    sid = _start(app, tenants, "developer")
    _update(
        app, sid, lambda s, session: subscriptions.mark_payment_succeeded(session, s, NOW)
    )
    sub = _update(app, sid, lambda s, _: subscriptions.cancel(s, NOW + timedelta(days=5)))
    assert sub.status == subscriptions.CANCELED
    assert sub.cancel_at_period_end is True

    # Still readable as canceled until period end, then expired.
    assert (
        subscriptions.effective_status(sub, NOW + timedelta(days=10))
        == subscriptions.CANCELED
    )
    later = NOW + timedelta(days=40)
    assert subscriptions.effective_status(sub, later) == subscriptions.EXPIRED
    _update(app, sid, lambda s, session: subscriptions.expire_due(session, later))
    assert _load(app, sid).status == subscriptions.EXPIRED


def test_immediate_cancel_ends_now(app, tenants):
    sid = _start(app, tenants, "developer")
    sub = _update(
        app,
        sid,
        lambda s, _: subscriptions.cancel(s, NOW, at_period_end=False, immediate=True),
    )
    assert sub.status == subscriptions.CANCELED
    assert sub.ended_at is not None


def test_uncancel_resumes(app, tenants):
    sid = _start(app, tenants, "developer")
    _update(
        app, sid, lambda s, session: subscriptions.mark_payment_succeeded(session, s, NOW)
    )
    _update(app, sid, lambda s, _: subscriptions.cancel(s, NOW))
    sub = _update(app, sid, lambda s, _: subscriptions.uncancel(s, NOW + timedelta(hours=1)))
    assert sub.status == subscriptions.ACTIVE
    assert sub.cancel_at_period_end is False


def test_illegal_transition_is_rejected(app, tenants):
    sid = _start(app, tenants, "developer")
    sub = _load(app, sid)
    # Expiry is terminal: it cannot return to active.
    sub.status = subscriptions.EXPIRED
    with pytest.raises(subscriptions.InvalidTransition):
        subscriptions.transition(sub, subscriptions.ACTIVE)
    assert sub.status == subscriptions.EXPIRED


def test_second_subscription_conflicts(app, tenants):
    _start(app, tenants, "developer")
    from tracewarden_api.problems import ProblemError

    with pytest.raises(ProblemError) as excinfo:
        _start(app, tenants, "business")
    assert excinfo.value.status == 409
