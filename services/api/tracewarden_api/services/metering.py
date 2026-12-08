"""Idempotent usage metering.

Each usage event carries a caller-visible event key. The
(tenant_id, event_key) unique constraint makes retries safe: a repeat
returns the original record instead of double counting.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tracewarden_api.models import UsageRecord


def record_usage(
    session: Session,
    *,
    tenant_id: str,
    event_key: str,
    metric: str,
    quantity: int = 1,
    occurred_at: datetime | None = None,
    source: str = "api",
    resource_type: str | None = None,
    resource_id: str | None = None,
    plan_slug: str | None = None,
    billing_period: str | None = None,
    billable: bool = False,
    detail: dict[str, Any] | None = None,
) -> tuple[UsageRecord, bool]:
    """Record usage once per event key.

    Returns (record, created) where created is False for an idempotent replay.
    """
    existing = session.scalar(
        select(UsageRecord).where(
            UsageRecord.tenant_id == tenant_id, UsageRecord.event_key == event_key
        )
    )
    if existing is not None:
        return existing, False

    record = UsageRecord(
        tenant_id=tenant_id,
        event_key=event_key,
        metric=metric,
        quantity=quantity,
        occurred_at=occurred_at or datetime.now(UTC),
        source=source,
        resource_type=resource_type,
        resource_id=resource_id,
        plan_slug=plan_slug,
        billing_period=billing_period,
        billable=billable,
        detail=detail or {},
    )
    session.add(record)
    try:
        session.flush()
    except IntegrityError:
        # Lost a concurrent race on the unique key: return the winner.
        session.rollback()
        existing = session.scalar(
            select(UsageRecord).where(
                UsageRecord.tenant_id == tenant_id, UsageRecord.event_key == event_key
            )
        )
        if existing is None:  # pragma: no cover - would mean a different constraint fired
            raise
        return existing, False
    return record, True
