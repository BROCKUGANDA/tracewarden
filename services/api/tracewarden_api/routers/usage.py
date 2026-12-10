"""Usage metering records and aggregates."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_scope
from tracewarden_api.models import UsageRecord
from tracewarden_api.routers._helpers import paginate
from tracewarden_api.schemas.common import Page
from tracewarden_api.schemas.traces import UsageRecordOut, UsageStatOut, UsageSummaryOut

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", response_model=Page[UsageRecordOut])
def list_usage(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    metric: str | None = None,
) -> Page[UsageRecordOut]:
    stmt = select(UsageRecord).where(UsageRecord.tenant_id == principal.tenant_id)
    if metric is not None:
        stmt = stmt.where(UsageRecord.metric == metric)
    stmt = stmt.order_by(UsageRecord.occurred_at.desc())
    return paginate(session, stmt, limit=limit, offset=offset, schema=UsageRecordOut)


@router.get("/summary", response_model=UsageSummaryOut)
def usage_summary(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    since: datetime | None = None,
    until: datetime | None = None,
) -> UsageSummaryOut:
    stmt = select(
        UsageRecord.metric,
        func.sum(UsageRecord.quantity),
        func.count(UsageRecord.id),
    ).where(UsageRecord.tenant_id == principal.tenant_id)
    if since is not None:
        stmt = stmt.where(UsageRecord.occurred_at >= since)
    if until is not None:
        stmt = stmt.where(UsageRecord.occurred_at <= until)
    rows = session.execute(stmt.group_by(UsageRecord.metric).order_by(UsageRecord.metric)).all()
    metrics = [
        UsageStatOut(metric=metric, quantity=int(quantity or 0), records=int(records))
        for metric, quantity, records in rows
    ]
    return UsageSummaryOut(
        period_start=since,
        period_end=until,
        metrics=metrics,
        total_records=sum(m.records for m in metrics),
    )
