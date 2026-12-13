"""Role-differentiated plan features: catalog validation and enforcement."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from tracewarden_api.commercial.entitlements import EntitlementContext, require_quota
from tracewarden_api.commercial.plans import (
    PlanRoleAdjustment,
    active_plan_row,
    load_catalog,
)
from tracewarden_api.problems import ProblemError
from tests.conftest import auth, sample_trace


# -- catalog validation -------------------------------------------------------


def test_shipped_catalog_parses_with_role_adjustments():
    catalog = load_catalog()
    research = catalog.get("research")
    assert research is not None
    assert research.role_adjustments["viewer"].quotas == {"analyses": 0, "exports": 0}
    assert catalog.get("enterprise").role_adjustments["viewer"].features_remove == [
        "audit_export_streaming"
    ]


def test_reseeding_role_adjustments_updates_in_place_without_a_version_bump(app):
    # Existing subscriptions are pinned to the plan version they were sold
    # under; a role-adjustment-only change must still reach them.
    from tracewarden_api.commercial.plans import seed_catalog

    factory = app.state.session_factory
    with factory() as session:
        rows = seed_catalog(session, load_catalog())
        session.commit()
        version_before = rows["research"].version

    catalog = load_catalog()
    catalog.get("research").role_adjustments = {
        "analyst": PlanRoleAdjustment(quotas={"exports": 3})
    }
    with factory() as session:
        rows = seed_catalog(session, catalog)
        session.commit()
        assert rows["research"].version == version_before
        assert rows["research"].role_adjustments == {
            "analyst": {"features_add": [], "features_remove": [], "quotas": {"exports": 3}}
        }


def test_role_adjustment_rejects_unknown_role_feature_conflicts_and_metrics():
    with pytest.raises(ValidationError):
        PlanRoleAdjustment(features_add=["x"], features_remove=["x"])
    with pytest.raises(ValidationError):
        PlanRoleAdjustment(quotas={"not_a_metric": 1})
    with pytest.raises(ValidationError):
        # Validated through PlanDefinition, which knows the role catalog.
        from tracewarden_api.commercial.plans import (
            PlanDefinition,
            PlanEntitlements,
            PlanQuotas,
        )

        PlanDefinition(
            slug="test",
            name="Test",
            tier=1,
            price_monthly=0,
            price_annual=0,
            entitlements=PlanEntitlements(),
            quotas=PlanQuotas(retention_days=1),
            role_adjustments={"wizard": PlanRoleAdjustment()},
        )


# -- HTTP: what each role sees -------------------------------------------------


def _set_role_adjustments(app, slug: str, adjustments: dict) -> None:
    factory = app.state.session_factory
    with factory() as session:
        plan = active_plan_row(session, slug)
        assert plan is not None
        plan.role_adjustments = adjustments
        session.commit()


def test_entitlements_are_role_aware(client, roles):
    as_viewer = client.get("/api/v1/billing/entitlements", headers=auth(roles["viewer"]))
    as_analyst = client.get("/api/v1/billing/entitlements", headers=auth(roles["analyst"]))
    assert as_viewer.status_code == 200 and as_analyst.status_code == 200
    assert as_viewer.json()["role"] == "viewer"
    # The shipped catalog gives viewers no write-metered credits.
    assert as_viewer.json()["quotas"]["analyses"] == 0
    assert as_analyst.json()["quotas"]["analyses"] == 1000


def test_role_adjustment_can_add_features(client, roles, app):
    _set_role_adjustments(app, "research", {"viewer": {"features_add": ["sso"]}})
    body = client.get("/api/v1/billing/entitlements", headers=auth(roles["viewer"])).json()
    assert "sso" in body["features"]
    analyst = client.get("/api/v1/billing/entitlements", headers=auth(roles["analyst"])).json()
    assert "sso" not in analyst["features"]


def test_role_quota_override_is_enforced(client, roles, app):
    _set_role_adjustments(app, "research", {"analyst": {"quotas": {"ingestions": 1}}})
    first = client.post(
        "/api/v1/traces", headers=auth(roles["analyst"]), json={"trace": sample_trace("t-1")}
    )
    assert first.status_code == 201
    second = client.post(
        "/api/v1/traces", headers=auth(roles["analyst"]), json={"trace": sample_trace("t-2")}
    )
    assert second.status_code == 402
    assert second.json()["type"].endswith("quota-exceeded")
    assert second.json()["limit"] == 1


# -- overage semantics --------------------------------------------------------


def _context(role: str, usage: dict[str, int] | None = None) -> EntitlementContext:
    plan = SimpleNamespace(
        slug="developer",
        quotas={"analyses": 5},
        entitlements={"features": ["trace_analysis"]},
        metered_overage={"analyses": 1},
        overage_allowed=True,
        role_adjustments={"analyst": {"quotas": {"analyses": 0}}},
    )
    now = datetime.now(UTC)
    return EntitlementContext(
        tenant_id="t",
        subscription=SimpleNamespace(status="active"),  # type: ignore[arg-type]
        plan=plan,  # type: ignore[arg-type]
        role_slug=role,
        period_start=now,
        period_end=now + timedelta(days=30),
        usage=usage or {"analyses": 5},
    )


def test_overage_absorbs_exhaustion_for_unadjusted_roles():
    require_quota(_context("owner"), "analyses")  # no raise: overage allowed


def test_role_quota_override_is_an_absolute_cap_without_overage():
    with pytest.raises(ProblemError) as exc:
        require_quota(_context("analyst"), "analyses")
    assert exc.value.status == 402
