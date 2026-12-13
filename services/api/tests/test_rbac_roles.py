"""Role matrix: who may do what, and that tenant boundaries hold."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from tracewarden_api.models import ApiCredential, Membership, Organization, Role, User
from tracewarden_api.security import generate_api_key, hash_api_key, key_prefix
from tests.conftest import Tenant, auth


def _member_id(app, tenant: Tenant) -> str:
    factory = app.state.session_factory
    with factory() as session:
        membership = session.scalar(select(Membership).where(Membership.tenant_id == tenant.org.id))
        assert membership is not None
        return membership.id


def _shared_tenant(app) -> dict[str, Tenant]:
    """One organization whose owner and admin are two different members.

    ``_make_tenant`` gives every tenant a single member, which cannot express
    "an admin acts on the owner of the same tenant".
    """
    factory = app.state.session_factory
    with factory() as session:
        org = Organization(name="Shared Co", slug="shared-co")
        session.add(org)
        session.flush()
        members: dict[str, Tenant] = {}
        for slug in ("owner", "admin"):
            role = session.scalar(select(Role).where(Role.slug == slug))
            assert role is not None
            user = User(email=f"{slug}@shared.test", display_name=slug)
            session.add(user)
            session.flush()
            session.add(Membership(tenant_id=org.id, user_id=user.id, role_id=role.id))
            raw = generate_api_key()
            session.add(
                ApiCredential(
                    tenant_id=org.id,
                    user_id=user.id,
                    name=f"{slug} key",
                    prefix=key_prefix(raw, 8),
                    hashed_key=hash_api_key(raw),
                    scopes=["traces:read", "organizations:read", "organizations:write"],
                )
            )
            members[slug] = Tenant(org=org, user=user, api_key=raw, role=slug)
        session.commit()
        return members


# -- writes require a role ---------------------------------------------------


@pytest.mark.parametrize(
    ("role", "status"),
    [("owner", 201), ("admin", 201), ("analyst", 403), ("viewer", 403)],
)
def test_only_admin_or_owner_members(client, roles, role, status):
    response = client.post(
        "/api/v1/organizations/current/members",
        headers=auth(roles[role]),
        json={"email": f"new-{role}@example.test", "role": "analyst"},
    )
    assert response.status_code == status
    if status == 403:
        assert response.json()["type"].endswith("insufficient-role")


@pytest.mark.parametrize(
    ("role", "status"),
    [("owner", 201), ("admin", 201), ("analyst", 403), ("viewer", 403)],
)
def test_only_admin_or_owner_creates_credentials(client, roles, role, status):
    response = client.post(
        "/api/v1/api-credentials",
        headers=auth(roles[role]),
        json={"name": f"key-{role}", "scopes": ["traces:read"]},
    )
    assert response.status_code == status


@pytest.mark.parametrize(
    ("role", "status"),
    [("owner", 200), ("admin", 403), ("analyst", 403), ("viewer", 403)],
)
def test_billing_management_is_owner_only(client, roles, role, status):
    # The subscription is provisioned lazily; cancel is the management action.
    client.get("/api/v1/billing/subscription", headers=auth(roles[role]))
    response = client.post(
        "/api/v1/billing/subscription/cancel",
        headers=auth(roles[role]),
        json={"at_period_end": True},
    )
    assert response.status_code == status


def test_every_role_can_read_its_own_plan_and_usage(client, roles):
    for tenant in roles.values():
        assert client.get("/api/v1/billing/subscription", headers=auth(tenant)).status_code == 200
        assert client.get("/api/v1/billing/entitlements", headers=auth(tenant)).status_code == 200
        assert client.get("/api/v1/usage/summary", headers=auth(tenant)).status_code == 200


# -- nobody outranks the owner check -----------------------------------------


def test_admin_cannot_grant_owner(client, app):
    members = _shared_tenant(app)
    admin_membership = _member_id(app, members["admin"])
    response = client.patch(
        f"/api/v1/organizations/current/members/{admin_membership}",
        headers=auth(members["admin"]),
        json={"role": "owner"},
    )
    assert response.status_code == 403
    assert response.json()["type"].endswith("insufficient-role")


def test_admin_cannot_change_or_remove_an_owner(client, app):
    members = _shared_tenant(app)
    owner_membership = _member_id(app, members["owner"])
    changed = client.patch(
        f"/api/v1/organizations/current/members/{owner_membership}",
        headers=auth(members["admin"]),
        json={"role": "viewer"},
    )
    assert changed.status_code == 403
    removed = client.delete(
        f"/api/v1/organizations/current/members/{owner_membership}",
        headers=auth(members["admin"]),
    )
    assert removed.status_code == 409


def test_members_of_other_tenants_are_invisible(client, roles, app):
    owner_membership = _member_id(app, roles["owner"])
    response = client.delete(
        f"/api/v1/organizations/current/members/{owner_membership}",
        headers=auth(roles["admin"]),
    )
    assert response.status_code == 404


# -- identity ------------------------------------------------------------------


def test_me_reports_role_and_scopes(client, roles):
    for slug, tenant in roles.items():
        response = client.get("/api/v1/me", headers=auth(tenant))
        assert response.status_code == 200
        body = response.json()
        assert body["role"] == slug
        assert body["tenant_id"] == tenant.org.id
        assert body["scopes"]


def test_credential_of_suspended_member_is_refused(client, roles, app):
    tenant = roles["viewer"]
    factory = app.state.session_factory
    with factory() as session:
        membership = session.scalar(select(Membership).where(Membership.tenant_id == tenant.org.id))
        membership.status = "suspended"
        session.commit()
    response = client.get("/api/v1/me", headers=auth(tenant))
    assert response.status_code == 403
    assert response.json()["type"].endswith("no-active-membership")


def test_role_catalog_lists_roles_with_member_counts(client, roles):
    response = client.get("/api/v1/organizations/current/roles", headers=auth(roles["owner"]))
    assert response.status_code == 200
    body = response.json()
    slugs = {row["slug"] for row in body}
    assert {"owner", "admin", "analyst", "viewer"} <= slugs
    owner = next(row for row in body if row["slug"] == "owner")
    assert owner["members"] == 1
    assert owner["name"]
    assert owner["rank"] >= 1


def test_role_catalog_requires_admin(client, roles):
    response = client.get("/api/v1/organizations/current/roles", headers=auth(roles["viewer"]))
    assert response.status_code == 403
    assert response.json()["type"].endswith("insufficient-role")
