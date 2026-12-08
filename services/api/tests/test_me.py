"""GET /api/v1/me reports the credential's real identity and role."""

from __future__ import annotations

from .conftest import auth


def test_me_requires_a_key(client):
    assert client.get("/api/v1/me").status_code == 401


def test_me_returns_role_for_owner(client, tenants):
    resp = client.get("/api/v1/me", headers=auth(tenants["alpha"]))
    assert resp.status_code == 200
    body = resp.json()
    assert body["role"] == "owner"
    assert body["organization_slug"] == "alpha"
    assert body["tenant_id"] == tenants["alpha"].org.id


def test_me_reports_lowest_role(client, tenants):
    body = client.get("/api/v1/me", headers=auth(tenants["viewer"])).json()
    assert body["role"] == "viewer"


def test_viewer_cannot_reach_admin_routes(client, tenants):
    # The web hides these pages for viewers; the API is the real boundary.
    resp = client.post(
        "/api/v1/api-credentials", headers=auth(tenants["viewer"]), json={"name": "nope"}
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "insufficient-role"
