"""Cross-tenant isolation: no endpoint may return another tenant's data."""

from __future__ import annotations

from .conftest import auth, sample_response, sample_trace


def _ingest(client, tenant, trace_id: str = "trace-iso"):
    resp = client.post(
        "/api/v1/traces",
        json={
            "trace": sample_trace(trace_id),
            "miner_response": sample_response(f"resp-{trace_id}"),
        },
        headers=auth(tenant),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_trace_from_other_tenant_is_invisible(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    trace = _ingest(client, alpha)

    # Beta cannot read Alpha's trace by id.
    resp = client.get(f"/api/v1/traces/{trace['id']}", headers=auth(beta))
    assert resp.status_code == 404

    # Beta's list does not include it.
    listing = client.get("/api/v1/traces", headers=auth(beta)).json()
    assert listing["total"] == 0
    assert all(item["id"] != trace["id"] for item in listing["items"])

    # Alpha does see it.
    own = client.get(f"/api/v1/traces/{trace['id']}", headers=auth(alpha))
    assert own.status_code == 200
    assert len(own.json()["events"]) == 2


def test_same_trace_id_can_exist_in_two_tenants(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    _ingest(client, alpha, "shared-id")
    # Same trace_id is a per-tenant namespace; Beta may ingest it too.
    _ingest(client, beta, "shared-id")
    # But duplicates within one tenant are rejected.
    dup = client.post(
        "/api/v1/traces", json={"trace": sample_trace("shared-id")}, headers=auth(alpha)
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "duplicate-trace"


def test_findings_are_tenant_scoped(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    trace = _ingest(client, alpha)
    analysis = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": trace["id"]},
        headers=auth(alpha),
    )
    # No miner response id -> 422, and nothing leaks.
    assert analysis.status_code == 422

    alpha_findings = client.get("/api/v1/findings", headers=auth(alpha)).json()
    beta_findings = client.get("/api/v1/findings", headers=auth(beta)).json()
    assert beta_findings["total"] == 0
    # All findings the alpha tenant sees belong to its own trace.
    for item in alpha_findings["items"]:
        assert item["trace_record_id"] == trace["id"]


def test_cannot_attach_foreign_trace_to_analysis(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    trace = _ingest(client, alpha)
    resp = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": trace["id"]},
        headers=auth(beta),
    )
    assert resp.status_code == 404
    assert resp.json()["code"] == "trace-not-found"


def test_org_endpoint_reports_own_org(client, tenants):
    for slug in ("alpha", "beta"):
        body = client.get(
            "/api/v1/organizations/current", headers=auth(tenants[slug])
        ).json()
        assert body["slug"] == slug


def test_members_only_listed_for_own_tenant(client, tenants):
    alpha = tenants["alpha"]
    members = client.get(
        "/api/v1/organizations/current/members", headers=auth(alpha)
    ).json()
    assert all(m["email"].endswith("@alpha.test") for m in members)


def test_authenticated_session_filter_hides_other_tenant_rows(client, app, tenants):
    from sqlalchemy import select

    from tracewarden_api.models.traces import TraceRecord

    alpha, beta = tenants["alpha"], tenants["beta"]
    record = _ingest(client, alpha)
    with app.state.session_factory() as session:
        session.info["tenant_id"] = beta.org.id
        assert session.scalar(select(TraceRecord).where(TraceRecord.id == record["id"])) is None


def test_authenticated_session_rejects_cross_tenant_orm_writes(app, tenants):
    import pytest

    from tracewarden_api.models.traces import TraceRecord

    alpha, beta = tenants["alpha"], tenants["beta"]
    with app.state.session_factory() as session:
        session.info["tenant_id"] = beta.org.id
        session.add(TraceRecord(tenant_id=alpha.org.id))
        with pytest.raises(ValueError, match="must match the authenticated session tenant"):
            session.flush()
