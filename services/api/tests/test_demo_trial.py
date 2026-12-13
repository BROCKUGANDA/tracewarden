"""The judge demo tenant: a real trial that ends, then a real upgrade.

Covers the shared demo tenant seeded by ``commercial.seed --demo``:
it starts on a trial with working metering, loses its entitlements when the
trial lapses (via the expiry sweep), and can upgrade back into service.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tracewarden_api.commercial.seed import ensure_demo_tenant
from tracewarden_api.commercial.subscriptions import (
    ACTIVE,
    EXPIRED,
    TRIALING,
    get_subscription,
)
from tracewarden_api.main import expire_lapsed_subscriptions
from tests.conftest import sample_trace


def _auth(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"}


@pytest.fixture
def demo(client, app):
    factory = app.state.session_factory
    with factory() as session:
        tenant_id, raw_key = ensure_demo_tenant(session, prefix_length=8)
        session.commit()
    assert raw_key is not None
    return {"tenant_id": tenant_id, "api_key": raw_key}


def test_demo_credential_is_marked_for_the_dashboard(client, demo):
    # The web app renders fixture-backed views only for this marker; it is
    # granted to the seeded demo tenant and to no other credential.
    response = client.get("/api/v1/me", headers=_auth(demo["api_key"]))
    assert response.status_code == 200
    assert "demo" in response.json()["scopes"]


def test_demo_tenant_starts_on_a_trial_and_is_idempotent(client, demo, app):
    factory = app.state.session_factory
    with factory() as session:
        subscription = get_subscription(session, demo["tenant_id"])
        assert subscription is not None
        assert subscription.status == TRIALING
        assert subscription.trial_ends_at is not None
        trial_window = (subscription.current_period_start, subscription.trial_ends_at)
    # A second seed keeps the tenant, key and trial window; no new key issues.
    with factory() as session:
        tenant_id, raw_key = ensure_demo_tenant(session, prefix_length=8)
        session.commit()
        subscription = get_subscription(session, tenant_id)
        assert tenant_id == demo["tenant_id"]
        assert raw_key is None
        assert (subscription.current_period_start, subscription.trial_ends_at) == trial_window

    response = client.get("/api/v1/billing/subscription", headers=_auth(demo["api_key"]))
    assert response.status_code == 200
    assert response.json()["status"] == TRIALING


def test_demo_tenant_meters_ingestion(client, demo):
    response = client.post(
        "/api/v1/traces", headers=_auth(demo["api_key"]), json={"trace": sample_trace()}
    )
    assert response.status_code == 201

    summary = client.get("/api/v1/usage/summary", headers=_auth(demo["api_key"]))
    assert summary.status_code == 200
    metrics = {row["metric"]: row["quantity"] for row in summary.json()["metrics"]}
    # Seed usage (12) plus the ingested trace.
    assert metrics["traces_ingested"] == 13


def test_lapsed_trial_loses_entitlements_after_the_sweep(client, demo, app):
    factory = app.state.session_factory
    with factory() as session:
        subscription = get_subscription(session, demo["tenant_id"])
        subscription.trial_ends_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()

    # The stored status still says trialing until the sweep runs; enforcement
    # reads the stored status, which is why the sweep must run.
    with factory() as session:
        assert get_subscription(session, demo["tenant_id"]).status == TRIALING

    assert expire_lapsed_subscriptions(factory) == 1
    with factory() as session:
        assert get_subscription(session, demo["tenant_id"]).status == EXPIRED

    blocked = client.post(
        "/api/v1/traces", headers=_auth(demo["api_key"]), json={"trace": sample_trace("trace-2")}
    )
    assert blocked.status_code == 402
    body = blocked.json()
    assert body["type"].endswith("subscription-inactive")
    assert body["action"] == "reactivate"


def test_expired_demo_can_upgrade_and_use_the_service_again(client, demo, app):
    factory = app.state.session_factory
    with factory() as session:
        get_subscription(session, demo["tenant_id"]).trial_ends_at = datetime.now(UTC) - timedelta(
            minutes=1
        )
        session.commit()
    expire_lapsed_subscriptions(factory)

    upgrade = client.post(
        "/api/v1/billing/subscription",
        headers=_auth(demo["api_key"]),
        json={"plan_slug": "developer", "billing_interval": "monthly", "seats": 1},
    )
    assert upgrade.status_code == 201
    assert upgrade.json()["subscription"]["status"] == ACTIVE
    assert upgrade.json()["subscription"]["plan_slug"] == "developer"

    allowed = client.post(
        "/api/v1/traces", headers=_auth(demo["api_key"]), json={"trace": sample_trace("trace-3")}
    )
    assert allowed.status_code == 201


def test_expire_due_is_a_noop_for_active_subscriptions(client, demo, app):
    factory = app.state.session_factory
    with factory() as session:
        subscription = get_subscription(session, demo["tenant_id"])
        subscription.trial_ends_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
    expire_lapsed_subscriptions(factory)
    # Upgrade, then sweep again: an active subscription is untouched.
    client.post(
        "/api/v1/billing/subscription",
        headers=_auth(demo["api_key"]),
        json={"plan_slug": "developer", "billing_interval": "monthly", "seats": 1},
    )
    assert expire_lapsed_subscriptions(factory) == 0
    with factory() as session:
        assert get_subscription(session, demo["tenant_id"]).status == ACTIVE
