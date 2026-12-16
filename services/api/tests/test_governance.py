"""Credential issuance, audit trail, policies, incidents, benchmarks, webhooks."""

from __future__ import annotations

from .conftest import auth, sample_trace


def test_credential_is_returned_once_then_hashed(client, app, tenants):
    tenant = tenants["alpha"]
    resp = client.post(
        "/api/v1/api-credentials", json={"name": "ci", "scopes": ["traces:write"]},
        headers=auth(tenant),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    raw = body["api_key"]
    assert raw.startswith("twk_")
    assert body["prefix"] == raw[:12]

    listing = client.get("/api/v1/api-credentials", headers=auth(tenant)).json()
    assert all("api_key" not in item for item in listing)
    ids = {item["id"] for item in listing}
    assert body["id"] in ids

    # The identity endpoint works for every valid key and exposes its scopes.
    ok = client.get("/api/v1/me", headers={"X-API-Key": raw})
    assert ok.status_code == 200
    assert ok.json()["scopes"] == ["traces:write"]

    # After revocation it does not.
    revoke = client.post(
        f"/api/v1/api-credentials/{body['id']}/revoke", headers=auth(tenant)
    )
    assert revoke.status_code == 200
    assert revoke.json()["revoked_at"] is not None
    denied = client.get("/api/v1/me", headers={"X-API-Key": raw})
    assert denied.status_code == 401


def test_scoped_credentials_limit_reads_and_writes(client, tenants):
    tenant = tenants["alpha"]
    read_key = client.post(
        "/api/v1/api-credentials",
        json={"name": "reader", "scopes": ["traces:read"]},
        headers=auth(tenant),
    ).json()["api_key"]
    read_auth = {"Authorization": f"Bearer {read_key}"}

    assert client.get("/api/v1/traces", headers=read_auth).status_code == 200
    denied_write = client.post(
        "/api/v1/traces", json={"trace": sample_trace("read-only")}, headers=read_auth
    )
    assert denied_write.status_code == 403, denied_write.text
    assert denied_write.json()["code"] == "insufficient-scope"
    assert denied_write.json()["required_scope"] == "traces:write"

    write_key = client.post(
        "/api/v1/api-credentials",
        json={"name": "writer", "scopes": ["traces:write"]},
        headers=auth(tenant),
    ).json()["api_key"]
    write_auth = {"Authorization": f"Bearer {write_key}"}
    created = client.post(
        "/api/v1/traces", json={"trace": sample_trace("write-only")}, headers=write_auth
    )
    assert created.status_code == 201, created.text

    denied_read = client.get("/api/v1/traces", headers=write_auth)
    assert denied_read.status_code == 403
    assert denied_read.json()["code"] == "insufficient-scope"
    assert denied_read.json()["required_scope"] == "traces:read"
    # A restricted key can always inspect its own identity and permissions.
    assert client.get("/api/v1/me", headers=write_auth).status_code == 200


def test_new_credentials_default_to_limited_read_scopes(client, tenants):
    created = client.post(
        "/api/v1/api-credentials", json={"name": "default-reader"}, headers=auth(tenants["alpha"])
    )
    assert created.status_code == 201, created.text
    assert created.json()["scopes"] == ["traces:read", "findings:read", "notifications:read"]


def test_empty_scope_principal_does_not_bypass_scope_checks():
    from tracewarden_api.deps import Principal

    principal = Principal(
        tenant_id="tenant-1",
        org=None,
        user=None,
        role_slug="owner",
        credential_id="credential-1",
        scopes=(),
    )
    assert not principal.has_scope("audit:read")


def test_credential_creation_rejects_empty_unknown_and_wildcard_scopes(client, tenants):
    for scopes in ([], ["not-a-real-scope"], ["*"]):
        response = client.post(
            "/api/v1/api-credentials",
            json={"name": "invalid", "scopes": scopes},
            headers=auth(tenants["alpha"]),
        )
        assert response.status_code == 422


def test_limited_credential_cannot_grant_scopes_it_does_not_hold(client, tenants):
    tenant = tenants["alpha"]
    issuer = client.post(
        "/api/v1/api-credentials",
        json={"name": "issuer", "scopes": ["credentials:write"]},
        headers=auth(tenant),
    ).json()["api_key"]
    response = client.post(
        "/api/v1/api-credentials",
        json={"name": "escalated", "scopes": ["traces:write"]},
        headers={"Authorization": f"Bearer {issuer}"},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "scope-escalation-forbidden"


def test_security_actions_are_audited(client, tenants):
    tenant = tenants["alpha"]
    client.post("/api/v1/api-credentials", json={"name": "audited"}, headers=auth(tenant))
    audit = client.get(
        "/api/v1/audit", params={"action": "api_credential.create"}, headers=auth(tenant)
    ).json()
    assert audit["total"] == 1
    record = audit["items"][0]
    assert record["resource_type"] == "api_credential"
    assert record["actor_user_id"] == tenant.user.id
    assert record["request_id"]


def test_audit_export_json_and_csv(client, tenants):
    tenant = tenants["alpha"]
    client.post("/api/v1/policies", json={"name": "p", "slug": "p1"}, headers=auth(tenant))

    as_json = client.get("/api/v1/audit/export", headers=auth(tenant))
    assert as_json.status_code == 200
    assert as_json.json()["records"][0]["action"] == "policy.create"

    as_csv = client.get("/api/v1/audit/export", params={"format": "csv"}, headers=auth(tenant))
    assert as_csv.status_code == 200
    assert as_csv.headers["content-type"].startswith("text/csv")
    assert "policy.create" in as_csv.text


def test_viewer_cannot_read_audit(client, tenants):
    resp = client.get("/api/v1/audit", headers=auth(tenants["viewer"]))
    assert resp.status_code == 403


def test_policy_crud(client, tenants):
    tenant = tenants["alpha"]
    created = client.post(
        "/api/v1/policies",
        json={"name": "Block exfil", "slug": "block-exfil", "severity_floor": "high"},
        headers=auth(tenant),
    )
    assert created.status_code == 201
    pid = created.json()["id"]
    dup = client.post(
        "/api/v1/policies", json={"name": "dup", "slug": "block-exfil"}, headers=auth(tenant)
    )
    assert dup.status_code == 409
    assert client.delete(f"/api/v1/policies/{pid}", headers=auth(tenant)).status_code == 204
    assert client.get("/api/v1/policies", headers=auth(tenant)).json() == []


def test_incident_lifecycle(client, tenants):
    tenant = tenants["alpha"]
    created = client.post(
        "/api/v1/incidents", json={"title": "Suspicious upload", "severity": "high"},
        headers=auth(tenant),
    )
    assert created.status_code == 201
    inc = created.json()
    assert inc["status"] == "open" and inc["resolved_at"] is None
    updated = client.patch(
        f"/api/v1/incidents/{inc['id']}", json={"status": "resolved"}, headers=auth(tenant)
    ).json()
    assert updated["status"] == "resolved"
    assert updated["resolved_at"] is not None


def test_incident_with_foreign_finding_is_rejected(client, app, tenants):
    from tracewarden_api.models import MinerResponseRecord

    from .conftest import sample_response, sample_trace

    alpha, beta = tenants["alpha"], tenants["beta"]
    trace = client.post(
        "/api/v1/traces",
        json={"trace": sample_trace(), "miner_response": sample_response()},
        headers=auth(alpha),
    ).json()
    with app.state.session_factory() as session:
        response_id = (
            session.query(MinerResponseRecord).filter_by(tenant_id=alpha.org.id).one().id
        )
    client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": trace["id"], "miner_response_id": response_id},
        headers=auth(alpha),
    )
    finding_id = client.get("/api/v1/findings", headers=auth(alpha)).json()["items"][0]["id"]

    resp = client.post(
        "/api/v1/incidents", json={"title": "x", "finding_id": finding_id}, headers=auth(beta)
    )
    assert resp.status_code == 404
    assert resp.json()["code"] == "finding-not-found"


def test_benchmark_versions(client, tenants):
    tenant = tenants["alpha"]
    dataset = client.post(
        "/api/v1/benchmarks/datasets",
        json={"name": "Exfil suite", "slug": "exfil-suite"},
        headers=auth(tenant),
    ).json()
    version = client.post(
        f"/api/v1/benchmarks/datasets/{dataset['id']}/versions",
        json={"version": "1.0.0", "case_count": 42},
        headers=auth(tenant),
    ).json()
    assert version["status"] == "draft"
    dup = client.post(
        f"/api/v1/benchmarks/datasets/{dataset['id']}/versions",
        json={"version": "1.0.0"},
        headers=auth(tenant),
    )
    assert dup.status_code == 409
    published = client.post(
        f"/api/v1/benchmarks/versions/{version['id']}/publish", headers=auth(tenant)
    ).json()
    assert published["status"] == "published"
    assert published["published_at"] is not None
    versions = client.get(
        f"/api/v1/benchmarks/datasets/{dataset['id']}/versions", headers=auth(tenant)
    ).json()
    assert versions[0]["version"] == "1.0.0"


def test_webhooks_crud(client, tenants):
    tenant = tenants["alpha"]
    created = client.post(
        "/api/v1/webhooks",
        json={"url": "https://hooks.example/tw", "events": ["finding.created", "incident.created", "finding.created"]},
        headers=auth(tenant),
    )
    assert created.status_code == 201
    body = created.json()
    assert body["events"] == ["finding.created", "incident.created"]
    assert client.delete(f"/api/v1/webhooks/{body['id']}", headers=auth(tenant)).status_code == 204
    assert client.get("/api/v1/webhooks", headers=auth(tenant)).json() == []


def test_webhook_requires_http_url(client, tenants):
    resp = client.post(
        "/api/v1/webhooks", json={"url": "ftp://nope", "events": ["x"]}, headers=auth(tenants["alpha"])
    )
    assert resp.status_code == 422


def test_webhook_rejects_unsafe_destinations(client, tenants):
    headers = auth(tenants["alpha"])
    unsafe_urls = [
        "http://hooks.example/tw",
        "https://127.0.0.1/hook",
        "https://[::1]/hook",
        "https://localhost/hook",
        "https://hooks.local/hook",
        "https://hooks.internal/hook",
        "https://user:secret@hooks.example/hook",
        "https://hooks.example/hook#fragment",
    ]

    for url in unsafe_urls:
        response = client.post(
            "/api/v1/webhooks",
            json={"url": url, "events": ["finding.created"]},
            headers=headers,
        )
        assert response.status_code == 422, (url, response.text)
