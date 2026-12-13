"""Projects, environments and privacy settings: CRUD, isolation and roles."""

from __future__ import annotations

from .conftest import auth


def _create_project(client, tenant, slug: str = "support-agent") -> dict:
    response = client.post(
        "/api/v1/projects",
        json={"name": slug.title(), "slug": slug, "description": "Agent deployment"},
        headers=auth(tenant),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_project_crud_and_tenant_isolation(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    project = _create_project(client, alpha)

    listing = client.get("/api/v1/projects", headers=auth(alpha)).json()
    assert [item["id"] for item in listing] == [project["id"]]
    assert listing[0]["slug"] == "support-agent"

    assert client.get(f"/api/v1/projects/{project['id']}", headers=auth(alpha)).status_code == 200

    # Another tenant can neither see nor address the project.
    assert client.get("/api/v1/projects", headers=auth(beta)).json() == []
    assert client.get(f"/api/v1/projects/{project['id']}", headers=auth(beta)).status_code == 404
    assert client.delete(f"/api/v1/projects/{project['id']}", headers=auth(beta)).status_code == 404

    assert (
        client.delete(f"/api/v1/projects/{project['id']}", headers=auth(alpha)).status_code == 204
    )
    assert client.get("/api/v1/projects", headers=auth(alpha)).json() == []


def test_project_slug_is_unique_per_tenant(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    _create_project(client, alpha, "shared-slug")

    duplicate = client.post(
        "/api/v1/projects",
        json={"name": "Dup", "slug": "shared-slug"},
        headers=auth(alpha),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "project-exists"

    # The namespace is per tenant.
    _create_project(client, beta, "shared-slug")


def test_environment_crud_with_optional_project(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    project = _create_project(client, alpha)

    grouped = client.post(
        "/api/v1/environments",
        json={
            "project_id": project["id"],
            "name": "Production",
            "slug": "production",
            "kind": "production",
        },
        headers=auth(alpha),
    )
    assert grouped.status_code == 201, grouped.text
    standalone = client.post(
        "/api/v1/environments",
        json={"name": "Shared sandbox", "slug": "sandbox", "kind": "testing"},
        headers=auth(alpha),
    )
    assert standalone.status_code == 201, standalone.text
    assert standalone.json()["project_id"] is None

    filtered = client.get(
        "/api/v1/environments", params={"project_id": project["id"]}, headers=auth(alpha)
    ).json()
    assert [item["id"] for item in filtered] == [grouped.json()["id"]]

    all_envs = client.get("/api/v1/environments", headers=auth(alpha)).json()
    assert {item["slug"] for item in all_envs} == {"production", "sandbox"}

    # Beta cannot see or delete Alpha's environments.
    assert client.get("/api/v1/environments", headers=auth(beta)).json() == []
    assert (
        client.delete(
            f"/api/v1/environments/{grouped.json()['id']}", headers=auth(beta)
        ).status_code
        == 404
    )

    assert (
        client.delete(
            f"/api/v1/environments/{standalone.json()['id']}", headers=auth(alpha)
        ).status_code
        == 204
    )


def test_environment_cannot_join_foreign_project(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    project = _create_project(client, alpha)

    response = client.post(
        "/api/v1/environments",
        json={"project_id": project["id"], "name": "Staging", "slug": "staging"},
        headers=auth(beta),
    )
    assert response.status_code == 404
    assert response.json()["code"] == "project-not-found"


def test_environment_slug_unique_within_scope(client, tenants):
    alpha = tenants["alpha"]
    project = _create_project(client, alpha)
    payload = {"project_id": project["id"], "name": "Prod", "slug": "prod"}
    assert client.post("/api/v1/environments", json=payload, headers=auth(alpha)).status_code == 201
    duplicate = client.post("/api/v1/environments", json=payload, headers=auth(alpha))
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "environment-exists"


def test_project_and_environment_writes_require_admin(client, tenants):
    viewer = tenants["viewer"]
    # Reads are allowed for a viewer-role member.
    assert client.get("/api/v1/projects", headers=auth(viewer)).status_code == 200
    assert client.get("/api/v1/environments", headers=auth(viewer)).status_code == 200

    denied_project = client.post(
        "/api/v1/projects", json={"name": "Nope", "slug": "nope"}, headers=auth(viewer)
    )
    assert denied_project.status_code == 403
    assert denied_project.json()["code"] == "insufficient-role"

    denied_env = client.post(
        "/api/v1/environments", json={"name": "Nope", "slug": "nope"}, headers=auth(viewer)
    )
    assert denied_env.status_code == 403
    assert denied_env.json()["code"] == "insufficient-role"


def test_privacy_settings_defaults_created_on_first_read(client, tenants):
    alpha = tenants["alpha"]
    first = client.get("/api/v1/settings/privacy", headers=auth(alpha))
    assert first.status_code == 200
    body = first.json()
    assert body["data_retention_days"] == 30
    assert body["training_opt_out"] is False
    assert body["region"] == "us-east-1"

    # The same row is returned on subsequent reads.
    second = client.get("/api/v1/settings/privacy", headers=auth(alpha)).json()
    assert second["id"] == body["id"]


def test_privacy_settings_update_and_tenant_isolation(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    updated = client.put(
        "/api/v1/settings/privacy",
        json={"data_retention_days": 365, "training_opt_out": True, "region": "eu-west-2"},
        headers=auth(alpha),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data_retention_days"] == 365
    assert updated.json()["training_opt_out"] is True
    assert updated.json()["region"] == "eu-west-2"

    # Beta still sees its own defaults.
    beta_settings = client.get("/api/v1/settings/privacy", headers=auth(beta)).json()
    assert beta_settings["data_retention_days"] == 30
    assert beta_settings["region"] == "us-east-1"


def test_privacy_settings_validation_and_roles(client, tenants):
    viewer = tenants["viewer"]
    assert client.get("/api/v1/settings/privacy", headers=auth(viewer)).status_code == 200

    denied = client.put(
        "/api/v1/settings/privacy", json={"region": "eu-west-2"}, headers=auth(viewer)
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "insufficient-role"

    invalid = client.put(
        "/api/v1/settings/privacy",
        json={"data_retention_days": -1, "region": "Not A Region"},
        headers=auth(tenants["alpha"]),
    )
    assert invalid.status_code == 422
