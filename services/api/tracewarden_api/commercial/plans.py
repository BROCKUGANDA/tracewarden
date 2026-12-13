"""Plan catalog: versioned configuration, validated by pydantic, seeded into the DB.

Prices and quotas are data (``config/plans.yaml``), never constants in code.
The catalog is validated on load and upserted into ``subscription_plans``; a
plan whose definition changes bumps its ``version`` so historical subscriptions
and invoices keep pointing at the definition they were sold under.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.models import SubscriptionPlan

DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[2] / "config" / "plans.yaml"

# Metric names metered against plan quotas, keyed by the usage_records.metric value.
QUOTA_METRICS = ("analyses", "ingestions", "exports")
# The fixed role catalog bootstrapped by the application (main.bootstrap_roles).
KNOWN_ROLE_SLUGS = ("owner", "admin", "analyst", "viewer")
USAGE_METRIC_TO_QUOTA = {
    "analysis_runs": "analyses",
    "traces_ingested": "ingestions",
    "exports": "exports",
}
QUOTA_TO_USAGE_METRIC = {v: k for k, v in USAGE_METRIC_TO_QUOTA.items()}


class MetricDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    unit: str
    description: str = ""


class PlanQuotas(BaseModel):
    """Per-period limits. ``None`` means unlimited."""

    model_config = ConfigDict(extra="forbid")

    analyses: int | None = Field(default=None, ge=0)
    ingestions: int | None = Field(default=None, ge=0)
    exports: int | None = Field(default=None, ge=0)
    retention_days: int = Field(ge=1)
    seats: int | None = Field(default=None, ge=1)

    def limit(self, metric: str) -> int | None:
        return getattr(self, metric)


class PlanEntitlements(BaseModel):
    model_config = ConfigDict(extra="forbid")

    features: list[str] = Field(default_factory=list)
    support_level: str = "community"
    sla_uptime: float | None = Field(default=None, ge=0, le=1)

    @field_validator("features")
    @classmethod
    def _dedupe_features(cls, value: list[str]) -> list[str]:
        seen: list[str] = []
        for feature in value:
            if feature not in seen:
                seen.append(feature)
        return seen


class PlanRoleAdjustment(BaseModel):
    """What one role inside the tenant gets on top of (or instead of) the plan.

    ``features_add``/``features_remove`` adjust the plan's feature list for
    that role; ``quotas`` replaces the per-period limit for named metrics.
    Tenant usage stays tenant-wide: only the limit the caller is checked
    against changes.
    """

    model_config = ConfigDict(extra="forbid")

    features_add: list[str] = Field(default_factory=list)
    features_remove: list[str] = Field(default_factory=list)
    quotas: dict[str, int | None] = Field(default_factory=dict)

    @field_validator("quotas")
    @classmethod
    def _known_quota_keys(cls, value: dict[str, int | None]) -> dict[str, int | None]:
        known = set(QUOTA_METRICS) | {"retention_days", "seats"}
        unknown = sorted(set(value) - known)
        if unknown:
            raise ValueError(f"role adjustment quotas must be plan quota keys; unknown {unknown}")
        return value

    @model_validator(mode="after")
    def _no_feature_conflict(self) -> PlanRoleAdjustment:
        conflict = sorted(set(self.features_add) & set(self.features_remove))
        if conflict:
            raise ValueError(f"a feature cannot be both added and removed: {conflict}")
        return self


class PlanDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(pattern="^[a-z][a-z0-9-]*$", max_length=32)
    name: str
    tier: int = Field(ge=1)
    description: str = ""
    price_monthly: int = Field(ge=0, description="Minor currency units per month.")
    price_annual: int = Field(ge=0, description="Minor currency units per year.")
    trial_days: int = Field(default=0, ge=0)
    entitlements: PlanEntitlements
    quotas: PlanQuotas
    overage_allowed: bool = False
    metered_overage: dict[str, int] = Field(default_factory=dict)
    role_adjustments: dict[str, PlanRoleAdjustment] = Field(default_factory=dict)

    @field_validator("role_adjustments")
    @classmethod
    def _known_roles(cls, value: dict[str, PlanRoleAdjustment]) -> dict[str, PlanRoleAdjustment]:
        unknown = sorted(set(value) - set(KNOWN_ROLE_SLUGS))
        if unknown:
            raise ValueError(f"role_adjustments keys must be known roles; unknown {unknown}")
        return value

    @model_validator(mode="after")
    def _check_overage(self) -> PlanDefinition:
        for metric, price in self.metered_overage.items():
            if metric not in QUOTA_METRICS:
                raise ValueError(f"metered_overage metric must be one of {QUOTA_METRICS}: {metric}")
            if price < 0:
                raise ValueError(f"metered_overage price must be non-negative: {metric}")
            if self.quotas.limit(metric) is None:
                raise ValueError(f"cannot price overage on an unlimited metric: {metric}")
        if self.metered_overage and not self.overage_allowed:
            raise ValueError("metered_overage requires overage_allowed")
        return self


class PlanCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    catalog_version: int = Field(ge=1)
    currency: str = Field(min_length=3, max_length=3)
    metrics: dict[str, MetricDefinition]
    plans: list[PlanDefinition]

    @model_validator(mode="after")
    def _check_catalog(self) -> PlanCatalog:
        slugs = [p.slug for p in self.plans]
        if len(slugs) != len(set(slugs)):
            raise ValueError("plan slugs must be unique")
        tiers = [p.tier for p in self.plans]
        if len(tiers) != len(set(tiers)):
            raise ValueError("plan tiers must be unique")
        missing = [m for m in QUOTA_METRICS if m not in self.metrics]
        if missing:
            raise ValueError(f"metrics must define every quota metric; missing {missing}")
        return self

    def get(self, slug: str) -> PlanDefinition | None:
        return next((p for p in self.plans if p.slug == slug), None)

    def default_plan(self) -> PlanDefinition:
        return min(self.plans, key=lambda p: p.tier)


def load_catalog(path: str | Path | None = None) -> PlanCatalog:
    """Read and validate the catalog document."""
    catalog_path = Path(path) if path is not None else DEFAULT_CATALOG_PATH
    with catalog_path.open("r", encoding="utf-8") as handle:
        raw: Any = yaml.safe_load(handle)
    if not isinstance(raw, dict):
        raise ValueError(f"plan catalog must be a mapping: {catalog_path}")
    return PlanCatalog.model_validate(raw)


def _catalog_by_slug(catalog: PlanCatalog) -> dict[str, PlanDefinition]:
    return {plan.slug: plan for plan in catalog.plans}


def seed_catalog(session: Session, catalog: PlanCatalog) -> dict[str, SubscriptionPlan]:
    """Upsert the catalog into ``subscription_plans``; returns the active rows by slug.

    A plan whose billable definition changed gets a new ``version`` and the old
    row is deactivated, so subscriptions and invoices pinned to the old version
    keep their history. Unchanged plans are left alone; re-seeding is
    idempotent. Role adjustments are access control, not billing, so they are
    updated in place on the current version instead of forcing a new one -
    otherwise existing subscriptions (pinned to their sold version) would never
    see a role change.
    """
    currency = catalog.currency.upper()
    result: dict[str, SubscriptionPlan] = {}
    for slug, definition in _catalog_by_slug(catalog).items():
        latest = session.scalars(
            select(SubscriptionPlan)
            .where(SubscriptionPlan.slug == slug)
            .order_by(SubscriptionPlan.version.desc())
        ).first()
        if latest is not None and _same_definition(latest, definition, currency):
            latest.catalog_version = catalog.catalog_version
            latest.description = definition.description
            latest.role_adjustments = _role_adjustments(definition)
            result[slug] = latest
            continue
        version = 1
        if latest is not None:
            latest.is_active = False
            version = latest.version + 1
        row = SubscriptionPlan(slug=slug, version=version)
        _apply(row, definition, catalog.catalog_version, currency)
        session.add(row)
        session.flush()
        result[slug] = row
    session.flush()
    return result


def _same_definition(row: SubscriptionPlan, definition: PlanDefinition, currency: str) -> bool:
    return (
        row.name == definition.name
        and row.tier == definition.tier
        and row.price_monthly == definition.price_monthly
        and row.price_annual == definition.price_annual
        and row.trial_days == definition.trial_days
        and row.quotas == definition.quotas.model_dump(mode="json")
        and row.metered_overage == definition.metered_overage
        and row.entitlements == definition.entitlements.model_dump(mode="json")
        and row.overage_allowed == definition.overage_allowed
        and row.currency == currency
    )


def _role_adjustments(definition: PlanDefinition) -> dict:
    return {
        role: adjustment.model_dump(mode="json")
        for role, adjustment in definition.role_adjustments.items()
    }


def _apply(
    row: SubscriptionPlan, definition: PlanDefinition, catalog_version: int, currency: str
) -> None:
    row.name = definition.name
    row.tier = definition.tier
    row.description = definition.description
    row.catalog_version = catalog_version
    row.currency = currency
    row.price_monthly = definition.price_monthly
    row.price_annual = definition.price_annual
    row.trial_days = definition.trial_days
    row.overage_allowed = definition.overage_allowed
    row.quotas = definition.quotas.model_dump(mode="json")
    row.metered_overage = dict(definition.metered_overage)
    row.entitlements = definition.entitlements.model_dump(mode="json")
    row.role_adjustments = _role_adjustments(definition)
    row.is_active = True


def active_plan_row(session: Session, slug: str) -> SubscriptionPlan | None:
    """The active (latest) version of a plan."""
    return session.scalars(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.slug == slug, SubscriptionPlan.is_active.is_(True))
        .order_by(SubscriptionPlan.version.desc())
    ).first()


def plan_row_for_subscription(
    session: Session, plan_slug: str, plan_version: int
) -> SubscriptionPlan | None:
    """The exact plan version a subscription was sold under, else the active one."""
    row = session.scalar(
        select(SubscriptionPlan).where(
            SubscriptionPlan.slug == plan_slug, SubscriptionPlan.version == plan_version
        )
    )
    return row or active_plan_row(session, plan_slug)


__all__ = [
    "DEFAULT_CATALOG_PATH",
    "KNOWN_ROLE_SLUGS",
    "MetricDefinition",
    "PlanCatalog",
    "PlanDefinition",
    "PlanEntitlements",
    "PlanQuotas",
    "PlanRoleAdjustment",
    "QUOTA_METRICS",
    "QUOTA_TO_USAGE_METRIC",
    "USAGE_METRIC_TO_QUOTA",
    "active_plan_row",
    "load_catalog",
    "plan_row_for_subscription",
    "seed_catalog",
]
