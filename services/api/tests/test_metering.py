"""Idempotent usage metering."""

from __future__ import annotations

from tracewarden_api.models import UsageRecord
from tracewarden_api.services.metering import record_usage


def test_record_usage_is_idempotent(app, tenants):
    tenant_id = tenants["alpha"].org.id
    factory = app.state.session_factory
    with factory() as session:
        first, created_a = record_usage(
            session, tenant_id=tenant_id, event_key="evt-1", metric="analysis_runs"
        )
        session.commit()
        second, created_b = record_usage(
            session, tenant_id=tenant_id, event_key="evt-1", metric="analysis_runs", quantity=5
        )
        session.commit()
        assert created_a is True
        assert created_b is False
        # A replay returns the original, unchanged quantity.
        assert second.id == first.id
        assert second.quantity == 1
        assert session.query(UsageRecord).filter_by(tenant_id=tenant_id).count() == 1


def test_same_event_key_in_different_tenants_is_independent(app, tenants):
    tenant_a = tenants["alpha"].org.id
    tenant_b = tenants["beta"].org.id
    factory = app.state.session_factory
    with factory() as session:
        a, created_a = record_usage(session, tenant_id=tenant_a, event_key="k", metric="m")
        b, created_b = record_usage(session, tenant_id=tenant_b, event_key="k", metric="m")
        session.commit()
        assert created_a and created_b
        assert a.id != b.id


def test_trace_ingestion_meters_once(client, tenants):
    from .conftest import auth, sample_trace

    tenant = tenants["alpha"]
    client.post("/api/v1/traces", json={"trace": sample_trace()}, headers=auth(tenant))
    summary = client.get("/api/v1/usage/summary", headers=auth(tenant)).json()
    metrics = {m["metric"]: m for m in summary["metrics"]}
    assert metrics["traces_ingested"]["quantity"] == 1
    assert metrics["traces_ingested"]["records"] == 1
