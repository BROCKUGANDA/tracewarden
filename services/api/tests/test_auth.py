"""Authentication and authorization rejection paths."""

from __future__ import annotations

from tracewarden_api.models import ApiCredential
from tracewarden_api.security import hash_api_key

from .conftest import Tenant, auth


def test_missing_key_is_rejected(client):
    resp = client.get("/api/v1/organizations/current")
    assert resp.status_code == 401
    assert resp.headers["content-type"].startswith("application/problem+json")
    body = resp.json()
    assert body["code"] == "not-authenticated"
    assert body["request_id"]


def test_invalid_key_is_rejected(client, tenants):
    resp = client.get(
        "/api/v1/organizations/current", headers={"Authorization": "Bearer twk_bogus_key_value"}
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "invalid-credential"


def test_x_api_key_header_is_accepted(client, tenants):
    tenant: Tenant = tenants["alpha"]
    resp = client.get("/api/v1/organizations/current", headers={"X-API-Key": tenant.api_key})
    assert resp.status_code == 200
    assert resp.json()["slug"] == "alpha"


def test_revoked_key_is_rejected(client, app, tenants):
    tenant = tenants["alpha"]
    with app.state.session_factory() as session:
        cred = session.query(ApiCredential).filter_by(tenant_id=tenant.org.id).one()
        cred.revoked_at = cred.created_at
        session.commit()
    resp = client.get("/api/v1/organizations/current", headers=auth(tenant))
    assert resp.status_code == 401


def test_viewer_cannot_administer(client, tenants):
    viewer = tenants["viewer"]
    resp = client.post(
        "/api/v1/api-credentials", json={"name": "nope"}, headers=auth(viewer)
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "insufficient-role"


def test_hashed_key_is_never_the_plaintext(client, app, tenants):
    tenant = tenants["alpha"]
    with app.state.session_factory() as session:
        cred = session.query(ApiCredential).filter_by(tenant_id=tenant.org.id).one()
        assert cred.hashed_key == hash_api_key(tenant.api_key)
        assert tenant.api_key not in cred.hashed_key
