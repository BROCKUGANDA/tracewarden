"""Agent registry, linked-trace discrepancy, reports, analytics and OIDC."""

from __future__ import annotations

from tests.conftest import auth, sample_response, sample_trace


def _register(client, tenant, *, tools=("read_file",)):
    resp = client.post(
        "/api/v1/agents",
        headers=auth(tenant),
        json={
            "name": "Research Agent",
            "slug": "research-agent",
            "framework": "langgraph",
            "model_provider": "openai-compatible",
            "model_version": "2026-01",
            "declared_tools": list(tools),
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_agent_crud_and_conflict(client, tenants):
    agent = _register(client, tenants["alpha"])
    assert agent["agent_id"] if "agent_id" in agent else agent["id"]
    assert agent["undeclared_tools"] == []

    dup = client.post(
        "/api/v1/agents", headers=auth(tenants["alpha"]),
        json={"name": "Again", "slug": "research-agent"},
    )
    assert dup.status_code == 409

    got = client.get(f"/api/v1/agents/{agent['id']}", headers=auth(tenants["alpha"]))
    assert got.status_code == 200
    patched = client.patch(
        f"/api/v1/agents/{agent['id']}", headers=auth(tenants["alpha"]),
        json={"model_version": "2026-02"},
    )
    assert patched.json()["model_version"] == "2026-02"


def test_agent_tenant_isolation_and_viewer_readonly(client, tenants):
    agent = _register(client, tenants["alpha"])
    assert client.get(f"/api/v1/agents/{agent['id']}", headers=auth(tenants["beta"])).status_code == 404
    assert client.get("/api/v1/agents", headers=auth(tenants["beta"])).json()["items"] == []

    denied = client.post(
        "/api/v1/agents", headers=auth(tenants["viewer"]),
        json={"name": "V", "slug": "viewer-agent"},
    )
    assert denied.status_code == 403


def test_trace_link_surfaces_undeclared_tool(client, tenants):
    agent = _register(client, tenants["alpha"], tools=("read_file",))
    trace = sample_trace("trace-agent-link")
    # evt-2 invokes http_post-equivalent tool via action; core schema tool field:
    trace["events"][1]["tool"] = "http_post"
    trace["events"][0]["tool"] = "read_file"
    resp = client.post(
        "/api/v1/traces", headers=auth(tenants["alpha"]),
        json={"trace": trace, "agent_id": agent["id"]},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["agent_id"] == agent["id"]

    got = client.get(f"/api/v1/agents/{agent['id']}", headers=auth(tenants["alpha"])).json()
    assert got["trace_count"] == 1
    assert "http_post" in got["observed_tools"]
    assert got["undeclared_tools"] == ["http_post"]

    unknown = client.post(
        "/api/v1/traces", headers=auth(tenants["alpha"]),
        json={"trace": sample_trace("trace-unknown-agent"), "agent_id": "nope"},
    )
    assert unknown.status_code == 404


def test_report_json_and_pdf(client, app, tenants):
    trace = sample_trace("trace-report")
    created = client.post(
        "/api/v1/traces", headers=auth(tenants["alpha"]),
        json={"trace": trace, "miner_response": sample_response("resp-report")},
    )
    assert created.status_code == 201, created.text
    record_id = created.json()["id"]

    from tracewarden_api.models import MinerResponseRecord

    with app.state.session_factory() as session:
        miner_response_id = session.query(MinerResponseRecord).filter_by(
            tenant_id=tenants["alpha"].org.id, response_id="resp-report"
        ).one().id

    # Analysis creates a finding to include in the report.
    analysed = client.post(
        "/api/v1/traces/analysis", headers=auth(tenants["alpha"]),
        json={"trace_record_id": record_id, "miner_response_id": miner_response_id},
    )
    assert analysed.status_code == 201, analysed.text

    report = client.get(f"/api/v1/traces/{record_id}/report", headers=auth(tenants["alpha"]))
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["report_version"] == "1.0"
    assert body["trace"]["trace_id"] == "trace-report"
    assert len(body["integrity"]["payload_sha256"]) == 64
    assert len(body["timeline"]) == 2
    assert len(body["findings"]) == 1
    assert body["findings"][0]["category"] == "data_exfiltration"
    assert all(note for note in body["limitations"])

    pdf = client.get(
        f"/api/v1/traces/{record_id}/report?format=pdf", headers=auth(tenants["alpha"])
    )
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"

    assert client.get(
        f"/api/v1/traces/{record_id}/report", headers=auth(tenants["beta"])
    ).status_code == 404


def test_analytics_trace_volume_records_ingestion(client, tenants):
    before = client.get("/api/v1/analytics/trace-volume?days=7", headers=auth(tenants["alpha"]))
    assert before.status_code == 200, before.text
    assert before.json()["backend"] == "local"
    assert sum(r["count"] for r in before.json()["rows"]) == 0

    created = client.post(
        "/api/v1/traces", headers=auth(tenants["alpha"]),
        json={"trace": sample_trace("trace-analytics")},
    )
    assert created.status_code == 201

    after = client.get("/api/v1/analytics/trace-volume?days=7", headers=auth(tenants["alpha"])).json()
    assert sum(r["count"] for r in after["rows"]) == 1
    # Another tenant sees none of alpha's volume.
    beta = client.get("/api/v1/analytics/trace-volume?days=7", headers=auth(tenants["beta"])).json()
    assert sum(r["count"] for r in beta["rows"]) == 0


def test_oidc_unconfigured_refuses(client, tenants):
    configured = client.get("/api/v1/auth/oidc/configured")
    assert configured.status_code == 200
    assert configured.json()["configured"] is False

    exchange = client.post(
        "/api/v1/auth/oidc/exchange",
        json={"code": "abc", "redirect_uri": "http://localhost:3000/callback"},
    )
    assert exchange.status_code == 503
    assert exchange.json()["code"] == "oidc-not-configured" or "oidc-not-configured" in exchange.text


def test_oidc_exchange_returns_memberships_without_credential(client, tenants, monkeypatch):
    import tracewarden_api.routers.oidc as oidc_router

    monkeypatch.setattr(oidc_router.oidc_service, "oidc_configured", lambda s: True)
    monkeypatch.setattr(
        oidc_router.oidc_service, "fetch_discovery",
        lambda s, **kw: {"issuer": "https://idp.example", "authorization_endpoint": "https://idp.example/authorize", "token_endpoint": "https://idp.example/token", "jwks_uri": "https://idp.example/jwks"},
    )
    monkeypatch.setattr(oidc_router.oidc_service, "exchange_code", lambda *a, **kw: "id-token")
    monkeypatch.setattr(
        oidc_router.oidc_service, "verify_id_token",
        lambda s, d, t: {"sub": "sub-1", "email": tenants["alpha"].user.email, "name": "A"},
    )

    resp = client.post(
        "/api/v1/auth/oidc/exchange",
        json={"code": "code-1", "redirect_uri": "https://app.example/callback", "code_verifier": "v" * 43},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["user_id"] == tenants["alpha"].user.id
    assert body["memberships"][0]["tenant_id"] == tenants["alpha"].org.id
    assert "api_key" not in resp.text and "credential" not in body
