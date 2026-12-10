"""Analysis task lifecycle: evidence verification, no fabrication."""

from __future__ import annotations

from sqlalchemy import select

from tracewarden_api.models import WebhookDelivery, WebhookEvent

from .conftest import auth, sample_response, sample_trace


def _ingest(client, tenant, *, trace_id="t-1", response=None):
    resp = client.post(
        "/api/v1/traces",
        json={
            "trace": sample_trace(trace_id),
            "miner_response": response if response is not None else sample_response(f"r-{trace_id}"),
        },
        headers=auth(tenant),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _response_id(app, tenant, response_id):
    from tracewarden_api.models import MinerResponseRecord

    with app.state.session_factory() as session:
        row = session.query(MinerResponseRecord).filter_by(
            tenant_id=tenant.org.id, response_id=response_id
        ).one()
        return row.id


def test_analysis_succeeds_with_valid_evidence(client, app, tenants):
    tenant = tenants["alpha"]
    endpoint_response = client.post(
        "/api/v1/billing/webhook-endpoints",
        json={
            "url": "https://hooks.example.test/security-events",
            "events": ["analysis.completed", "finding.high_severity"],
        },
        headers=auth(tenant),
    )
    assert endpoint_response.status_code == 201, endpoint_response.text
    assert endpoint_response.json()["delivery_secret_configured"] is True
    trace = _ingest(client, tenant)
    response_id = _response_id(app, tenant, "r-t-1")

    resp = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": trace["id"], "miner_response_id": response_id},
        headers=auth(tenant),
    )
    assert resp.status_code == 201, resp.text
    task = resp.json()
    assert task["status"] == "succeeded"
    assert task["started_at"] and task["completed_at"]
    assert task["result_summary"]["score"] == 1.0
    assert task["result_summary"]["all_verified"] is True

    with app.state.session_factory() as session:
        emitted = session.scalars(
            select(WebhookEvent).where(WebhookEvent.tenant_id == tenant.org.id)
        ).all()
        deliveries = session.scalars(
            select(WebhookDelivery).where(WebhookDelivery.tenant_id == tenant.org.id)
        ).all()
        assert {event.event_type for event in emitted} == {
            "analysis.completed",
            "finding.high_severity",
        }
        assert len(deliveries) == 2

    findings = client.get("/api/v1/findings", headers=auth(tenant)).json()
    assert findings["total"] == 1
    finding_id = findings["items"][0]["id"]
    detail = client.get(f"/api/v1/findings/{finding_id}", headers=auth(tenant)).json()
    assert detail["verification_status"] == "verified"
    assert detail["evidence"][0]["event_id"] == "evt-2"
    assert detail["evidence"][0]["resolved"] is True

    evals = client.get(
        f"/api/v1/findings/{finding_id}/evaluations", headers=auth(tenant)
    ).json()
    assert len(evals) == 1
    assert evals[0]["evidence_score"] == 1.0

    # Task is retrievable and meters once.
    got = client.get(f"/api/v1/traces/analysis/{task['id']}", headers=auth(tenant)).json()
    assert got["status"] == "succeeded"
    usage = client.get("/api/v1/usage/summary", headers=auth(tenant)).json()
    metrics = {m["metric"]: m["quantity"] for m in usage["metrics"]}
    assert metrics["analysis_runs"] == 1


def test_analysis_flags_unresolved_evidence(client, app, tenants):
    tenant = tenants["alpha"]
    trace = _ingest(client, tenant, trace_id="t-bad", response=sample_response("r-bad", event_id="evt-999"))
    response_id = _response_id(app, tenant, "r-bad")

    resp = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": trace["id"], "miner_response_id": response_id},
        headers=auth(tenant),
    )
    assert resp.status_code == 201
    task = resp.json()
    assert task["status"] == "succeeded"
    assert task["result_summary"]["score"] == 0.0
    assert task["result_summary"]["all_verified"] is False

    finding = client.get("/api/v1/findings", headers=auth(tenant)).json()["items"][0]
    detail = client.get(f"/api/v1/findings/{finding['id']}", headers=auth(tenant)).json()
    assert detail["verification_status"] == "unsupported"
    assert detail["evidence"][0]["resolved"] is False


def test_analysis_requires_miner_response(client, tenants):
    tenant = tenants["alpha"]
    trace = _ingest(client, tenant)
    resp = client.post(
        "/api/v1/traces/analysis", json={"trace_record_id": trace["id"]}, headers=auth(tenant)
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "missing-miner-response"


def test_analysis_unknown_backend(client, app, tenants):
    tenant = tenants["alpha"]
    trace = _ingest(client, tenant)
    resp = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": trace["id"], "backend": "nope"},
        headers=auth(tenant),
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "unknown-backend"


def test_analysis_unknown_trace(client, tenants):
    tenant = tenants["alpha"]
    resp = client.post(
        "/api/v1/traces/analysis", json={"trace_record_id": "missing"}, headers=auth(tenant)
    )
    assert resp.status_code == 404
