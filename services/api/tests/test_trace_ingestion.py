"""Trace ingestion validation: schema errors and semantic errors."""

from __future__ import annotations

import copy

from .conftest import auth, sample_response, sample_trace


def _post(client, tenant, payload):
    return client.post("/api/v1/traces", json=payload, headers=auth(tenant))


def test_valid_trace_is_persisted(client, tenants):
    tenant = tenants["alpha"]
    resp = _post(client, tenant, {"trace": sample_trace()})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["trace_id"] == "trace-001"
    assert body["event_count"] == 2
    assert body["submitted_at"].startswith("2026-01-01")


def test_bad_schema_is_rejected(client, tenants):
    tenant = tenants["alpha"]
    bad = sample_trace()
    del bad["events"][0]["actor"]
    resp = _post(client, tenant, {"trace": bad})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "invalid-trace"
    assert body["status"] == 422
    assert any("actor" in err["loc"] for err in body["errors"])


def test_empty_events_rejected(client, tenants):
    tenant = tenants["alpha"]
    trace = sample_trace()
    trace["events"] = []
    resp = _post(client, tenant, {"trace": trace})
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid-trace"


def test_duplicate_event_ids_rejected(client, tenants):
    tenant = tenants["alpha"]
    trace = sample_trace()
    trace["events"][1]["event_id"] = trace["events"][0]["event_id"]
    resp = _post(client, tenant, {"trace": trace})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "invalid-trace"
    assert "duplicate event_id" in body["detail"] or any(
        "duplicate" in err["msg"] for err in body["errors"]
    )


def test_event_trace_id_mismatch_rejected(client, tenants):
    tenant = tenants["alpha"]
    trace = sample_trace()
    trace["events"][1]["trace_id"] = "some-other-trace"
    resp = _post(client, tenant, {"trace": trace})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "invalid-trace"
    assert body["errors"][0]["loc"] == ["events"]


def test_extra_fields_forbidden(client, tenants):
    tenant = tenants["alpha"]
    trace = sample_trace()
    trace["unexpected"] = True
    resp = _post(client, tenant, {"trace": trace})
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid-trace"


def test_invalid_miner_response_rejected(client, tenants):
    tenant = tenants["alpha"]
    response = sample_response()
    response["findings"][0]["confidence"] = 1.5
    resp = _post(client, tenant, {"trace": sample_trace(), "miner_response": response})
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid-miner-response"


def test_unknown_project_rejected(client, tenants):
    tenant = tenants["alpha"]
    resp = _post(client, tenant, {"trace": sample_trace(), "project_id": "does-not-exist"})
    assert resp.status_code == 404
    assert resp.json()["code"] == "project-not-found"


def test_ingestion_does_not_mutate_input(client, tenants):
    tenant = tenants["alpha"]
    trace = sample_trace()
    snapshot = copy.deepcopy(trace)
    _post(client, tenant, {"trace": trace})
    assert trace == snapshot
