"""Commercial platform tests: plan catalog loading and seeding.

Prices and quotas come from config/plans.yaml, so these tests prove the code
reads them from data and validates them rather than embedding them.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from tracewarden_api.commercial.plans import (
    DEFAULT_CATALOG_PATH,
    PlanCatalog,
    load_catalog,
    seed_catalog,
)
from tracewarden_api.models import SubscriptionPlan


def test_catalog_loads_all_four_tiers():
    catalog = load_catalog()
    assert [p.slug for p in catalog.plans] == ["research", "developer", "business", "enterprise"]
    assert catalog.currency == "USD"
    assert catalog.get("developer") is not None
    assert catalog.default_plan().slug == "research"


def test_catalog_prices_are_data_not_code():
    """Changing the document changes the price; no code constant is involved."""
    catalog = load_catalog()
    developer = catalog.get("developer")
    assert developer is not None
    assert developer.price_monthly == 4900

    raw = DEFAULT_CATALOG_PATH.read_text(encoding="utf-8")
    edited = raw.replace("price_monthly: 4900", "price_monthly: 5900")
    path = DEFAULT_CATALOG_PATH.parent / "_edited_plans.yaml"
    path.write_text(edited, encoding="utf-8")
    try:
        edited_catalog = load_catalog(path)
        assert edited_catalog.get("developer").price_monthly == 5900  # type: ignore[union-attr]
    finally:
        path.unlink()


def test_invalid_catalog_is_rejected():
    raw = DEFAULT_CATALOG_PATH.read_text(encoding="utf-8")
    broken = raw.replace("seats: 10", "seats: 0")  # seats has ge=1
    path = DEFAULT_CATALOG_PATH.parent / "_broken_plans.yaml"
    path.write_text(broken, encoding="utf-8")
    try:
        with pytest.raises(ValidationError):
            load_catalog(path)
    finally:
        path.unlink()


def test_overage_requires_price_and_allowance():
    document = {
        "catalog_version": 1,
        "currency": "USD",
        "metrics": {
            "analyses": {"label": "A", "unit": "a"},
            "ingestions": {"label": "I", "unit": "i"},
            "exports": {"label": "E", "unit": "e"},
        },
        "plans": [
            {
                "slug": "solo",
                "name": "Solo",
                "tier": 1,
                "price_monthly": 0,
                "price_annual": 0,
                "entitlements": {"features": []},
                "quotas": {"analyses": 10, "retention_days": 30},
                "overage_allowed": False,
                "metered_overage": {"analyses": 1},
            }
        ],
    }
    with pytest.raises(ValidationError):
        PlanCatalog.model_validate(document)


def test_seed_is_idempotent_and_versions_on_change(app):
    catalog = load_catalog()
    factory = app.state.session_factory
    with factory() as session:
        first = seed_catalog(session, catalog)
        session.commit()
        second = seed_catalog(session, catalog)
        session.commit()
        assert first["developer"].version == second["developer"].version == 1
        total = session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.slug == "developer"))
        assert total is not None

        # A changed definition creates version 2 and deactivates version 1.
        changed_doc = catalog.model_dump(mode="json")
        for plan in changed_doc["plans"]:
            if plan["slug"] == "developer":
                plan["price_monthly"] = 9900
        changed = seed_catalog(session, PlanCatalog.model_validate(changed_doc))
        session.commit()
        assert changed["developer"].version == 2
        versions = session.scalars(
            select(SubscriptionPlan)
            .where(SubscriptionPlan.slug == "developer")
            .order_by(SubscriptionPlan.version)
        ).all()
        assert [(v.version, v.is_active) for v in versions] == [(1, False), (2, True)]
        assert versions[1].price_monthly == 9900
