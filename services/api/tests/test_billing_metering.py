"""Auditable usage metering for billing: idempotency and reconciliation.

A billing event carries an idempotency key (``event_key``); the unique
``(tenant_id, event_key)`` constraint means a retried or duplicated charge is
recorded once. The reconciliation report proves metered totals against plan
quotas.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from tracewarden_api.models import UsageRecord
from tracewarden_api.services.metering import record_usage

from .conftest import auth, sample_trace


def test_duplicate_billing_event_is_rejected(app, tenants):
    tenant_id = tenants["alpha"].org.id
    factory = app.state.session_factory
    with factory() as session:
        first, created_a = record_usage(
            session,
            tenant_id=tenant_id,
            event_key="invoice:INV-1:charge",
            metric="analysis_runs",
            quantity=10,
            detail={"invoice": "INV-1"},
        )
        session.commit()
        # A duplicate webhook/retry of the same charge.
        second, created_b = record_usage(
            session,
            tenant_id=tenant_id,
            event_key="invoice:INV-1:charge",
            metric="analysis_runs",
            quantity=10,
        )
        session.commit()
        assert created_a is True
        assert created_b is False
        assert second.id == first.id
        assert second.quantity == 10
        assert session.query(UsageRecord).filter_by(tenant_id=tenant_id).count() == 1


def test_duplicate_event_hits_database_constraint(app, tenants):
    """Even bypassing the service check, the unique constraint refuses a duplicate."""
    tenant_id = tenants["alpha"].org.id
    factory = app.state.session_factory
    with factory() as session:
        record_usage(session, tenant_id=tenant_id, event_key="k", metric="exports")
        session.commit()
    with factory() as session:
        session.add(
            UsageRecord(
                tenant_id=tenant_id,
                event_key="k",
                metric="exports",
                quantity=1,
                occurred_at=datetime.now(UTC),
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_reconciliation_report(client, app, tenants):
    tenant = tenants["alpha"]
    client.get("/api/v1/billing/subscription", headers=auth(tenant))  # provision
    client.post("/api/v1/traces", json={"trace": sample_trace("rec-1")}, headers=auth(tenant))
    report = client.get("/api/v1/billing/usage/reconciliation", headers=auth(tenant)).json()
    ingestions = next(m for m in report["metrics"] if m["metric"] == "ingestions")
    assert ingestions["recorded"] == 1
    assert ingestions["event_count"] == 1
    assert ingestions["quota"] == 5000
    assert ingestions["overage"] == 0
    assert report["total_overage_amount"] == 0


def test_usage_records_carry_billing_attribution(app, tenants):
    tenant_id = tenants["alpha"].org.id
    factory = app.state.session_factory
    with factory() as session:
        record, _ = record_usage(
            session, tenant_id=tenant_id, event_key="b-1", metric="exports", billable=True
        )
        session.commit()
        assert record.billable is True
        # Set by the billing job when the period is invoiced.
        assert record.billing_period is None
