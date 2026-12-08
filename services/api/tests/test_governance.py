"""Credential issuance, audit trail, policies, incidents, benchmarks, webhooks."""

from __future__ import annotations

from .conftest import auth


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

    # The newly minted key authenticates.
    ok = client.get("/api/v1/organizations/current", headers={"X-API-Key": raw})
    assert ok.status_code == 200

    # After revocation it does not.
    revoke = client.post(
        f"/api/v1/api-credentials/{body['id']}/revoke", headers=auth(tenant)
    )
    assert revoke.status_code == 200
    assert revoke.json()["revoked_at"] is not None
    denied = client.get("/api/v1/organizations/current", headers={"X-API-Key": raw})
    assert denied.status_code == 401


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
