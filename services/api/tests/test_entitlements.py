"""Entitlement and quota enforcement, end to end over HTTP.

The tenant's plan comes from the seeded catalog. A trace ingestion is metered
against the ``ingestions`` quota, so the tests drive real requests until the
quota is exhausted and assert that the next one is blocked with a 402 problem
document carrying the upgrade path.
"""

from __future__ import annotations

from .conftest import auth, sample_trace


def _provision(client, tenant) -> None:
    """Create the tenant's subscription (default plan) via the billing API."""
    resp = client.get("/api/v1/billing/subscription", headers=auth(tenant))
    assert resp.status_code == 200, resp.text


def _set_plan(app, tenant_id: str, slug: str) -> None:
    from tracewarden_api.commercial.plans import active_plan_row
    from tracewarden_api.commercial.subscriptions import get_subscription

    with app.state.session_factory() as session:
        plan = active_plan_row(session, slug)
        assert plan is not None
        subscription = get_subscription(session, tenant_id)
        assert subscription is not None
        subscription.plan_slug = plan.slug
        subscription.plan_version = plan.version
        session.commit()


def _ingest(client, tenant, trace_id: str):
    return client.post(
        "/api/v1/traces", json={"trace": sample_trace(trace_id)}, headers=auth(tenant)
    )


def test_entitlements_report_plan_and_usage(client, tenants):
    tenant = tenants["alpha"]
    body = client.get("/api/v1/billing/entitlements", headers=auth(tenant)).json()
    assert body["plan"] == "research"
    assert body["quotas"]["analyses"] == 1000
    assert "trace_analysis" in body["features"]
    assert body["usage"]["ingestions"] == 0
    assert body["remaining"]["ingestions"] == 5000


def test_under_quota_is_allowed_over_quota_is_blocked(client, app, tenants):
    tenant = tenants["alpha"]
    _provision(client, tenant)
    _set_plan(app, tenant.org.id, "research")
    # Research allows 5000 ingestions; shrink the quota in the seeded row to 2
    # so the test can exhaust it quickly without changing code constants.
    from tracewarden_api.models import SubscriptionPlan

    with app.state.session_factory() as session:
        row = session.query(SubscriptionPlan).filter_by(slug="research", is_active=True).one()
        row.quotas = {**row.quotas, "ingestions": 2}
        session.commit()

    assert _ingest(client, tenant, "t-1").status_code == 201
    assert _ingest(client, tenant, "t-2").status_code == 201

    blocked = _ingest(client, tenant, "t-3")
    assert blocked.status_code == 402
    assert blocked.headers["content-type"].startswith("application/problem+json")
    problem = blocked.json()
    assert problem["code"] == "quota-exceeded"
    assert problem["metric"] == "ingestions"
    assert problem["limit"] == 2
    assert problem["used"] == 2
    assert problem["upgrade_url"] == "/billing/plans"
    assert problem["action"] == "upgrade"
    assert problem["request_id"]


def test_overage_entitled_plan_is_not_blocked(client, app, tenants):
    tenant = tenants["alpha"]
    _provision(client, tenant)
    _set_plan(app, tenant.org.id, "developer")
    from tracewarden_api.models import SubscriptionPlan

    with app.state.session_factory() as session:
        row = session.query(SubscriptionPlan).filter_by(slug="developer", is_active=True).one()
        row.quotas = {**row.quotas, "ingestions": 1}
        session.commit()

    assert _ingest(client, tenant, "o-1").status_code == 201
    # Developer prices overage, so the second ingestion is billed, not blocked.
    assert _ingest(client, tenant, "o-2").status_code == 201

    recon = client.get("/api/v1/billing/usage/reconciliation", headers=auth(tenant)).json()
    ingestions = next(m for m in recon["metrics"] if m["metric"] == "ingestions")
    assert ingestions["overage"] == 1
    assert ingestions["overage_price"] == 1
    assert ingestions["overage_amount"] == 1


def test_unlimited_plan_never_blocks(client, app, tenants):
    tenant = tenants["alpha"]
    _provision(client, tenant)
    _set_plan(app, tenant.org.id, "enterprise")
    body = client.get("/api/v1/billing/entitlements", headers=auth(tenant)).json()
    assert body["quotas"]["ingestions"] is None
    assert body["remaining"]["ingestions"] is None
    for i in range(3):
        assert _ingest(client, tenant, f"e-{i}").status_code == 201


def test_inactive_subscription_blocks_service(client, app, tenants):
    tenant = tenants["alpha"]
    _provision(client, tenant)
    from tracewarden_api.commercial.subscriptions import cancel, get_subscription

    with app.state.session_factory() as session:
        subscription = get_subscription(session, tenant.org.id)
        assert subscription is not None
        from datetime import UTC, datetime

        cancel(subscription, datetime.now(UTC), at_period_end=False)
        session.commit()
    resp = _ingest(client, tenant, "blocked")
    assert resp.status_code == 402
    assert resp.json()["code"] == "subscription-inactive"


def test_feature_not_entitled_is_rejected(client, app, tenants):
    from tracewarden_api.commercial.enforcement import enforce_feature
    from tracewarden_api.problems import ProblemError
    import pytest

    tenant = tenants["alpha"]
    _provision(client, tenant)
    _set_plan(app, tenant.org.id, "research")
    with app.state.session_factory() as session:
        with pytest.raises(ProblemError) as excinfo:
            enforce_feature(session, tenant.org.id, "sso", role_slug="owner")
    assert excinfo.value.status == 402
    assert excinfo.value.code == "feature-not-entitled"
    assert excinfo.value.extra["feature"] == "sso"

    # Business includes sso.
    _set_plan(app, tenant.org.id, "business")
    with app.state.session_factory() as session:
        enforce_feature(session, tenant.org.id, "sso", role_slug="owner")
