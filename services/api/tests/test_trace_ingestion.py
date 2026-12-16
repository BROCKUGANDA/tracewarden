"""Trace ingestion validation: schema errors and semantic errors."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from tracewarden_core import TraceEvent
from tracewarden_core.integrity import verify_event_integrity_hash
from tracewarden_api.models import (
    TraceEventRecord,
    TraceIngestionIdempotency,
    TraceRecord,
)
from tracewarden_api.problems import ProblemError
from tracewarden_api.services.trace_ingestion_idempotency import (
    IngestionReservation,
    reserve_adapter_ingestion,
)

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


def test_trace_list_search_filters_by_trace_id(client, tenants):
    tenant = tenants["alpha"]
    assert _post(client, tenant, {"trace": sample_trace("palette-needle-1")}).status_code == 201
    assert _post(client, tenant, {"trace": sample_trace("other-trace-2")}).status_code == 201
    hits = client.get("/api/v1/traces?search=needle", headers=auth(tenant)).json()
    assert [t["trace_id"] for t in hits["items"]] == ["palette-needle-1"]
    # Tenant isolation: beta's search never sees alpha traces.
    beta = tenants["beta"]
    foreign = client.get("/api/v1/traces?search=needle", headers=auth(beta)).json()
    assert foreign["items"] == []


def test_ingestion_seals_and_persists_event_integrity_hashes(client, app, tenants):
    tenant = tenants["alpha"]
    resp = _post(client, tenant, {"trace": sample_trace()})
    assert resp.status_code == 201, resp.text
    with app.state.session_factory() as session:
        events = session.scalars(
            select(TraceEventRecord).where(TraceEventRecord.tenant_id == tenant.org.id)
        ).all()
    assert len(events) == 2
    for record in events:
        event = TraceEvent.model_validate(record.payload)
        assert verify_event_integrity_hash(event)


def test_ingestion_rejects_event_with_mismatched_integrity_hash(client, tenants):
    tenant = tenants["alpha"]
    trace = sample_trace()
    trace["events"][0]["integrity_hash"] = "sha256:" + "0" * 64
    resp = _post(client, tenant, {"trace": trace})
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid-event-integrity-hash"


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


def test_trace_detail_returns_the_complete_core_event_shape(client, tenants):
    tenant = tenants["alpha"]
    created = _post(client, tenant, {"trace": sample_trace("detail-trace")})
    record_id = created.json()["id"]

    detail = client.get(
        f"/api/v1/traces/{record_id}", headers=auth(tenant)
    )

    assert detail.status_code == 200, detail.text
    assert detail.json()["trace_id"] == "detail-trace"
    assert detail.json()["events"]
    for event in detail.json()["events"]:
        assert event["trace_id"] == "detail-trace"
        assert "integrity_hash" in event
        assert "permission_context" in event


def test_adapter_reservation_blocks_other_workers_and_reclaims_expired_lease(
    app, tenants
):
    tenant_id = tenants["alpha"].org.id
    fingerprint = "a" * 64
    with app.state.session_factory() as session:
        first = reserve_adapter_ingestion(
            session,
            tenant_id=tenant_id,
            idempotency_key="shared-reservation",
            request_fingerprint=fingerprint,
            lease_seconds=60,
        )
    assert isinstance(first, IngestionReservation)

    with app.state.session_factory() as session:
        with pytest.raises(ProblemError) as error:
            reserve_adapter_ingestion(
                session,
                tenant_id=tenant_id,
                idempotency_key="shared-reservation",
                request_fingerprint=fingerprint,
                lease_seconds=60,
            )
    assert error.value.code == "ingestion-in-progress"

    with app.state.session_factory() as session:
        row = session.scalar(
            select(TraceIngestionIdempotency).where(
                TraceIngestionIdempotency.tenant_id == tenant_id,
                TraceIngestionIdempotency.idempotency_key == "shared-reservation",
            )
        )
        assert row is not None
        row.lease_until = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()

    with app.state.session_factory() as session:
        reclaimed = reserve_adapter_ingestion(
            session,
            tenant_id=tenant_id,
            idempotency_key="shared-reservation",
            request_fingerprint=fingerprint,
            lease_seconds=60,
        )

    assert isinstance(reclaimed, IngestionReservation)
    assert reclaimed.lease_token != first.lease_token
    assert reclaimed.created_at == first.created_at


def test_adapter_gateway_persists_normalized_trace_and_replays_idempotently(
    client, tenants, monkeypatch
):
    from tracewarden_api.routers import traces as trace_router

    calls = []
    normalized = sample_trace("adapter-trace")

    def normalize(_settings, tenant_id, envelope):
        calls.append((tenant_id, envelope))
        return {
            "trace": normalized,
            "normalization": {
                "status": "accepted",
                "redaction": {"count": 0, "fields": []},
                "quarantine": [],
                "artifact": {"sha256": "a" * 64},
            },
        }

    monkeypatch.setattr(trace_router, "call_internal_ingestion", normalize, raising=False)
    tenant = tenants["alpha"]
    body = {
        "adapter": "structured-json",
        "payload": {"events": [{"event_id": "raw-event"}]},
        "source_system": "collector",
    }
    headers = {**auth(tenant), "Idempotency-Key": "adapter-ingest-1"}

    first = client.post("/api/v1/traces/adapters", json=body, headers=headers)
    replay = client.post("/api/v1/traces/adapters", json=body, headers=headers)

    assert first.status_code == 201, first.text
    assert replay.status_code == 201, replay.text
    assert first.json()["trace"]["trace_id"] == "adapter-trace"
    assert first.json()["normalization"]["artifact"]["sha256"] == "a" * 64
    assert first.json()["replayed"] is False
    assert replay.json()["replayed"] is True
    assert len(calls) == 1
    assert calls[0][0] == tenant.org.id


def test_adapter_gateway_rejects_idempotency_key_payload_conflict(
    client, tenants, monkeypatch
):
    from tracewarden_api.routers import traces as trace_router

    calls = []

    def normalize(_settings, _tenant_id, envelope):
        calls.append(envelope)
        return {
            "trace": sample_trace("conflict-trace"),
            "normalization": {"status": "accepted"},
        }

    monkeypatch.setattr(trace_router, "call_internal_ingestion", normalize, raising=False)
    tenant = tenants["alpha"]
    headers = {**auth(tenant), "Idempotency-Key": "adapter-ingest-conflict"}
    first = client.post(
        "/api/v1/traces/adapters",
        json={"adapter": "structured-json", "payload": {"events": [1]}},
        headers=headers,
    )
    conflict = client.post(
        "/api/v1/traces/adapters",
        json={"adapter": "structured-json", "payload": {"events": [2]}},
        headers=headers,
    )

    assert first.status_code == 201, first.text
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "idempotency-conflict"
    assert len(calls) == 1


def test_adapter_gateway_rejects_invalid_scope_before_calling_normalizer(
    client, tenants, monkeypatch
):
    from tracewarden_api.routers import traces as trace_router

    calls = []

    def normalize(*args):
        calls.append(args)
        return {"trace": sample_trace("should-not-exist"), "normalization": {}}

    monkeypatch.setattr(trace_router, "call_internal_ingestion", normalize)
    response = client.post(
        "/api/v1/traces/adapters",
        json={
            "adapter": "structured-json",
            "payload": {"events": []},
            "project_id": "unknown-project",
        },
        headers={**auth(tenants["alpha"]), "Idempotency-Key": "invalid-scope-1"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "project-not-found"
    assert calls == []


def test_adapter_gateway_retries_after_upstream_failure_without_partial_trace(
    client, app, tenants, monkeypatch
):
    from tracewarden_api.routers import traces as trace_router

    calls = 0

    def normalize(*_args):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ProblemError(
                504,
                "trace-ingestion-timeout",
                "Gateway Timeout",
                detail="retry safely",
            )
        return {"trace": sample_trace("retry-adapter-trace"), "normalization": {"status": "accepted"}}

    monkeypatch.setattr(trace_router, "call_internal_ingestion", normalize)
    tenant = tenants["alpha"]
    headers = {**auth(tenant), "Idempotency-Key": "retry-adapter-key"}
    body = {"adapter": "structured-json", "payload": {"events": []}}

    failed = client.post("/api/v1/traces/adapters", json=body, headers=headers)
    retried = client.post("/api/v1/traces/adapters", json=body, headers=headers)

    assert failed.status_code == 504
    assert retried.status_code == 201, retried.text
    assert retried.json()["replayed"] is False
    assert calls == 2
    with app.state.session_factory() as session:
        assert session.scalar(select(TraceRecord).where(TraceRecord.trace_id == "retry-adapter-trace"))
        reservation = session.scalar(
            select(TraceIngestionIdempotency).where(
                TraceIngestionIdempotency.tenant_id == tenant.org.id,
                TraceIngestionIdempotency.idempotency_key == "retry-adapter-key",
            )
        )
        assert reservation is not None
        assert reservation.status == "completed"
