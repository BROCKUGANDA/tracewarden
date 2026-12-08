"""Mint an owner API key for the TRACEWARDEN web dashboard tenant.

Run in the deployed API venv from services/api:
    .venv/bin/python scripts/create_web_tenant_key.py

Prints the raw key once (it is only ever stored hashed). Idempotent: reuses
the tenant/user if they already exist, and revokes nothing.
"""

from __future__ import annotations

import sys

from sqlalchemy import select

from tracewarden_api.config import get_settings
from tracewarden_api.db import create_db_engine, create_session_factory, init_db
from tracewarden_api.models import ApiCredential, Membership, Organization, Role, User
from tracewarden_api.security import generate_api_key, hash_api_key, key_prefix

SLUG = "tracewarden"
EMAIL = "web@tracewarden.aiazimara.com"
NAME = "web-dashboard"


def main() -> int:
    settings = get_settings()
    engine = create_db_engine(settings)
    init_db(engine)
    factory = create_session_factory(engine)
    with factory() as session:
        org = session.scalar(select(Organization).where(Organization.slug == SLUG))
        if org is None:
            org = Organization(name="TRACEWARDEN", slug=SLUG)
            session.add(org)
            session.flush()
        user = session.scalar(select(User).where(User.email == EMAIL))
        if user is None:
            user = User(email=EMAIL, display_name="TRACEWARDEN web")
            session.add(user)
            session.flush()
        role = session.scalar(select(Role).where(Role.slug == "owner"))
        if role is None:
            print("owner role missing: run the API once to bootstrap roles", file=sys.stderr)
            return 1
        membership = session.scalar(
            select(Membership).where(
                Membership.tenant_id == org.id, Membership.user_id == user.id
            )
        )
        if membership is None:
            session.add(Membership(tenant_id=org.id, user_id=user.id, role_id=role.id))

        raw = generate_api_key()
        session.add(
            ApiCredential(
                tenant_id=org.id,
                user_id=user.id,
                name=NAME,
                prefix=key_prefix(raw, settings.api_key_prefix_length),
                hashed_key=hash_api_key(raw),
            )
        )
        session.commit()
        print(f"tenant={org.id} user={user.id}")
        print(f"TW_WEB_API_KEY={raw}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
