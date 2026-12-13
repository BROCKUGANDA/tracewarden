"""Audit log access and export."""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.commercial.enforcement import enforce_quota
from tracewarden_api.config import Settings
from tracewarden_api.deps import Principal, get_db, get_settings_dep, require_role
from tracewarden_api.services.metering import record_usage
from tracewarden_api.models import AuditRecord
from tracewarden_api.routers._helpers import paginate
from tracewarden_api.schemas.common import Page
from tracewarden_api.schemas.traces import AuditRecordOut

router = APIRouter(prefix="/audit", tags=["audit"])


def _query(
    tenant_id: str,
    action: str | None,
    resource_type: str | None,
    since: datetime | None,
    until: datetime | None,
):
    stmt = select(AuditRecord).where(AuditRecord.tenant_id == tenant_id)
    if action:
        stmt = stmt.where(AuditRecord.action == action)
    if resource_type:
        stmt = stmt.where(AuditRecord.resource_type == resource_type)
    if since:
        stmt = stmt.where(AuditRecord.created_at >= since)
    if until:
        stmt = stmt.where(AuditRecord.created_at <= until)
    return stmt.order_by(AuditRecord.created_at.desc())


@router.get("", response_model=Page[AuditRecordOut])
def list_audit(
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    action: str | None = None,
    resource_type: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> Page[AuditRecordOut]:
    stmt = _query(principal.tenant_id, action, resource_type, since, until)
    return paginate(session, stmt, limit=limit, offset=offset, schema=AuditRecordOut)


@router.get("/export")
def export_audit(
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
    format: str = Query("json", pattern="^(json|csv)$"),
    action: str | None = None,
    resource_type: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    settings: Settings = Depends(get_settings_dep),
) -> Response:
    enforce_quota(session, principal.tenant_id, "exports", role_slug=principal.role_slug, settings=settings)
    record_usage(
        session,
        tenant_id=principal.tenant_id,
        event_key=f"export.audit:{getattr(request.state, 'request_id', None) or uuid.uuid4().hex}",
        metric="exports",
        resource_type="audit_export",
    )
    session.commit()
    rows = session.scalars(
        _query(principal.tenant_id, action, resource_type, since, until).limit(10_000)
    ).all()
    if format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            ["id", "created_at", "actor_user_id", "action", "resource_type", "resource_id",
             "outcome", "request_id", "detail"]
        )
        for r in rows:
            writer.writerow(
                [r.id, r.created_at.isoformat(), r.actor_user_id or "", r.action,
                 r.resource_type, r.resource_id or "", r.outcome, r.request_id or "",
                 json.dumps(r.detail, sort_keys=True)]
            )
        return Response(
            content=buffer.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=audit-export.csv"},
        )
    payload = [
        {
            "id": r.id,
            "created_at": r.created_at.isoformat(),
            "actor_user_id": r.actor_user_id,
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "outcome": r.outcome,
            "request_id": r.request_id,
            "detail": r.detail,
        }
        for r in rows
    ]
    return Response(
        content=json.dumps({"records": payload}, sort_keys=True),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=audit-export.json"},
    )
