"""Public transparency endpoint: unauthenticated, sourced, honest when empty."""

from __future__ import annotations

import pytest
from tracewarden_api.routers import public_transparency

from .conftest import auth, sample_response, sample_trace


@pytest.fixture(autouse=True)
def _clear_cache():
    public_transparency._cache["payload"] = None
    public_transparency._cache["expires"] = 0.0
    yield
    public_transparency._cache["payload"] = None
    public_transparency._cache["expires"] = 0.0


def test_transparency_empty_db_is_honest(client):
    resp = client.get("/api/v1/public/transparency")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert abs(sum(body["scoring_weights"].values()) - 1.0) < 1e-9
    assert body["checks_version"]
    assert body["limitations"]
    evaluations = body["metrics"]["evaluations_30d"]
    assert evaluations["n"] == 0
    assert evaluations["value"] is None
    assert evaluations["window"] == "30d"
    assert evaluations["source"] == "evaluation_results"
    assert evaluations["observed_at"]
    assert body["metrics"]["findings_verified"]["value"] is None


def test_transparency_counts_seeded_finding(client, app, tenants):
    tenant = tenants["alpha"]
    ingest = client.post(
        "/api/v1/traces",
        json={"trace": sample_trace("t-public"), "miner_response": sample_response("r-public")},
        headers=auth(tenant),
    )
    assert ingest.status_code == 201, ingest.text
    from tracewarden_api.models import MinerResponseRecord

    with app.state.session_factory() as session:
        record_id = (
            session.query(MinerResponseRecord)
            .filter_by(tenant_id=tenant.org.id, response_id="r-public")
            .one()
            .id
        )
    analysis = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": ingest.json()["id"], "miner_response_id": record_id},
        headers=auth(tenant),
    )
    assert analysis.status_code == 201, analysis.text

    resp = client.get("/api/v1/public/transparency")
    assert resp.status_code == 200, resp.text
    metrics = resp.json()["metrics"]
    assert metrics["evaluations_30d"]["n"] == 1
    assert metrics["evaluations_30d"]["value"] == 1.0
    assert metrics["findings_verified"]["n"] == 1
    assert metrics["findings_verified"]["value"] == 1.0
    assert metrics["mean_evidence_score_30d"]["value"] == pytest.approx(1.0)
