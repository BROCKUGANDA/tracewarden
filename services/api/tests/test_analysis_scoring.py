"""API analysis scoring mode: evidence_only composite is disclosed, never silent."""

from __future__ import annotations

from .conftest import auth, sample_response, sample_trace


def _ingest_and_analyze(client, app, tenant, *, trace_id, response):
    resp = client.post(
        "/api/v1/traces",
        json={"trace": sample_trace(trace_id), "miner_response": response},
        headers=auth(tenant),
    )
    assert resp.status_code == 201, resp.text
    trace_record_id = resp.json()["id"]

    from tracewarden_api.models import MinerResponseRecord

    with app.state.session_factory() as session:
        row = session.query(MinerResponseRecord).filter_by(
            tenant_id=tenant.org.id, response_id=response["response_id"]
        ).one()
        response_record_id = row.id

    resp = client.post(
        "/api/v1/traces/analysis",
        json={
            "trace_record_id": trace_record_id,
            "miner_response_id": response_record_id,
        },
        headers=auth(tenant),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _evaluation(client, tenant, task_id):
    # Evaluations are reachable via the finding; fetch the trace's finding then its evaluations.
    findings = client.get("/api/v1/findings", headers=auth(tenant)).json()["items"]
    assert findings, "expected at least one finding"
    finding_id = findings[-1]["id"]
    evals = client.get(f"/api/v1/findings/{finding_id}/evaluations", headers=auth(tenant)).json()
    assert len(evals) == 1
    return evals[0]


def test_honest_evidence_scores_one_with_evidence_only_mode(client, app, tenants):
    tenant = tenants["alpha"]
    task = _ingest_and_analyze(
        client, app, tenant, trace_id="t-score-ok", response=sample_response("r-score-ok")
    )
    assert task["status"] == "succeeded"
    evaluation = _evaluation(client, tenant, task["id"])
    assert evaluation["evidence_score"] == 1.0
    assert evaluation["details"]["scoring_mode"] == "evidence_only"
    assert evaluation["details"]["components"]["evidence"] == 1.0
    assert (
        evaluation["details"]["component_basis"]["calibration"]
        == "unavailable_without_ground_truth"
    )


def test_fabricated_evidence_scores_below_one(client, app, tenants):
    tenant = tenants["alpha"]
    task = _ingest_and_analyze(
        client,
        app,
        tenant,
        trace_id="t-score-bad",
        response=sample_response("r-score-bad", event_id="evt-fabricated"),
    )
    assert task["status"] == "succeeded"
    evaluation = _evaluation(client, tenant, task["id"])
    assert evaluation["evidence_score"] < 1.0
    assert evaluation["details"]["scoring_mode"] == "evidence_only"
    assert evaluation["details"]["components"]["remediation"] == 0.0
