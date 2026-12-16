"""Seed the plan catalog (and optionally a judge demo tenant) into the database.

Usage::

    .venv/Scripts/python.exe -m tracewarden_api.commercial.seed
    .venv/Scripts/python.exe -m tracewarden_api.commercial.seed --catalog config/plans.yaml
    .venv/Scripts/python.exe -m tracewarden_api.commercial.seed --demo

Reads ``config/plans.yaml`` (or ``--catalog``), validates it, and upserts it into
``subscription_plans``. Idempotent: re-running with an unchanged catalog makes
no new plan versions.

``--demo`` additionally ensures one shared demo tenant on the default plan's
trial: an owner user, an API key (printed once), a subscription in
``trialing``, and a little idempotent usage so the metering views have data.
Re-running keeps the existing tenant, key and trial window untouched.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.commercial.plans import (
    DEFAULT_CATALOG_PATH,
    PlanCatalog,
    active_plan_row,
    load_catalog,
    seed_catalog,
)
from tracewarden_api.commercial.subscriptions import start_subscription
from tracewarden_api.config import get_settings
from tracewarden_api.db import create_db_engine, create_session_factory

DEMO_ORG_SLUG = "judge-demo"
DEMO_ORG_NAME = "Judge Demo"
DEMO_USER_EMAIL = "judge-demo@tracewarden.dev"
DEMO_KEY_NAME = "judge demo key"


def seed(
    catalog: PlanCatalog | None = None, catalog_path: str | Path | None = None
) -> dict[str, int]:
    """Seed the catalog using application settings; returns slug -> version."""
    catalog = catalog or load_catalog(catalog_path)
    engine = create_db_engine(get_settings())
    factory = create_session_factory(engine)
    try:
        with factory() as session:
            rows = seed_catalog(session, catalog)
            session.commit()
            return {slug: row.version for slug, row in rows.items()}
    finally:
        engine.dispose()


def ensure_demo_tenant(
    session: Session, *, plan_slug: str = "research", prefix_length: int = 8
) -> tuple[str, str | None]:
    """Ensure the shared demo tenant on a trial; returns (tenant_id, raw key or None).

    The raw key is only returned when one is created: an existing tenant keeps
    its credential, whose raw value cannot be recovered from the stored hash.
    """
    from tracewarden_api.models import ApiCredential, Membership, Organization, Role, User
    from tracewarden_api.scopes import DEMO_SCOPE, SUPPORTED_API_SCOPES
    from tracewarden_api.security import generate_api_key, hash_api_key, key_prefix

    org = session.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    raw_key: str | None = None
    if org is None:
        org = Organization(name=DEMO_ORG_NAME, slug=DEMO_ORG_SLUG)
        session.add(org)
    session.flush()

    user = session.scalar(select(User).where(User.email == DEMO_USER_EMAIL))
    if user is None:
        user = User(email=DEMO_USER_EMAIL, display_name="Judge Demo")
        session.add(user)
        session.flush()

    owner_role = session.scalar(select(Role).where(Role.slug == "owner"))
    assert owner_role is not None  # bootstrapped at startup
    membership = session.scalar(
        select(Membership).where(Membership.tenant_id == org.id, Membership.user_id == user.id)
    )
    if membership is None:
        session.add(Membership(tenant_id=org.id, user_id=user.id, role_id=owner_role.id))

    credential = session.scalar(select(ApiCredential).where(ApiCredential.tenant_id == org.id))
    if credential is None:
        raw_key = generate_api_key()
        session.add(
            ApiCredential(
                tenant_id=org.id,
                user_id=user.id,
                name=DEMO_KEY_NAME,
                prefix=key_prefix(raw_key, prefix_length),
                hashed_key=hash_api_key(raw_key),
                scopes=sorted({*SUPPORTED_API_SCOPES, DEMO_SCOPE}),
            )
        )
    elif DEMO_SCOPE not in credential.scopes or not SUPPORTED_API_SCOPES <= set(credential.scopes):
        # Existing demo keys gain the marker (unlocks labeled fixtures in
        # the dashboard, never API access by itself) plus any supported
        # scopes added since the key was issued.
        credential.scopes = sorted({*credential.scopes, *SUPPORTED_API_SCOPES, DEMO_SCOPE})

    from tracewarden_api.commercial.subscriptions import get_subscription

    if get_subscription(session, org.id) is None:
        plan = active_plan_row(session, plan_slug)
        if plan is None:
            raise RuntimeError(f"plan '{plan_slug}' is not seeded")
        start_subscription(session, tenant_id=org.id, plan=plan, now=datetime.now(UTC))

    # A little usage per metric so usage views are not empty; event keys make
    # this idempotent across re-runs.
    from tracewarden_api.services.metering import record_usage

    now = datetime.now(UTC)
    for metric, quantity in (("traces_ingested", 12), ("analysis_runs", 7), ("exports", 1)):
        record_usage(
            session,
            tenant_id=org.id,
            event_key=f"demo-seed:{metric}",
            metric=metric,
            quantity=quantity,
            occurred_at=now - timedelta(minutes=5),
            source="seed",
        )
    session.flush()
    return org.id, raw_key


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed the TRACEWARDEN plan catalog.")
    parser.add_argument(
        "--catalog",
        default=str(DEFAULT_CATALOG_PATH),
        help="Path to the plan catalog (default: config/plans.yaml).",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Also ensure the shared judge demo tenant (trial subscription + API key).",
    )
    parser.add_argument(
        "--demo-plan",
        default="research",
        help="Plan the demo tenant trials on (default: research).",
    )
    args = parser.parse_args(argv)
    versions = seed(catalog_path=args.catalog)
    for slug, version in sorted(versions.items()):
        print(f"{slug}: v{version}")
    if args.demo:
        engine = create_db_engine(get_settings())
        factory = create_session_factory(engine)
        try:
            # Roles are normally bootstrapped by app startup; a fresh database
            # seeded from the CLI needs the same fixed catalog.
            from tracewarden_api.main import bootstrap_roles

            bootstrap_roles(factory)
            with factory() as session:
                tenant_id, raw_key = ensure_demo_tenant(
                    session,
                    plan_slug=args.demo_plan,
                    prefix_length=get_settings().api_key_prefix_length,
                )
                session.commit()
        finally:
            engine.dispose()
        print(f"demo tenant: {tenant_id}")
        if raw_key is not None:
            print(f"demo api key (shown once): {raw_key}")
        else:
            print("demo tenant already had a credential; its key was not re-issued")
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    sys.exit(main())
