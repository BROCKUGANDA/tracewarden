"""Incident tracking for the current tenant."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import FindingRecord, Incident
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit, paginate
from tracewarden_api.schemas.common import Page
from tracewarden_api.schemas.traces import IncidentCreate, IncidentOut, IncidentUpdate

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=Page[IncidentOut])
def list_incidents(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: str | None = None,
) -> Page[IncidentOut]:
    stmt = select(Incident).where(Incident.tenant_id == principal.tenant_id)
    if status is not None:
        stmt = stmt.where(Incident.status == status)
    stmt = stmt.order_by(Incident.opened_at.desc())
    return paginate(session, stmt, limit=limit, offset=offset, schema=IncidentOut)


@router.post("", response_model=IncidentOut, status_code=201)
def create_incident(
    body: IncidentCreate,
    request: Request,
    principal: Principal = Depends(require_role("analyst")),
    session: Session = Depends(get_db),
) -> IncidentOut:
    if body.finding_id is not None:
        finding = session.scalar(
            select(FindingRecord).where(
                FindingRecord.id == body.finding_id,
                FindingRecord.tenant_id == principal.tenant_id,
            )
        )
        if finding is None:
            raise ProblemError(404, "finding-not-found", "Not Found", detail="Unknown finding.")
    incident = Incident(
        tenant_id=principal.tenant_id,
        incident_ref=f"INC-{uuid.uuid4().hex[:10].upper()}",
        title=body.title,
        severity=body.severity,
        status="open",
        finding_id=body.finding_id,
        opened_at=datetime.now(UTC),
        summary=body.summary,
    )
    session.add(incident)
    session.flush()
    from tracewarden_api.services.notifications import notify

    notify(
        session,
        principal.tenant_id,
        kind="incident.opened",
        title=f"Incident opened: {body.title}",
        body=body.summary or body.severity,
        dedupe_key=f"incident:{incident.id}",
    )
    audit(
        session, request, principal, action="incident.create", resource_type="incident",
        resource_id=incident.id, detail={"severity": body.severity},
    )
    session.commit()
    return IncidentOut.model_validate(incident)


@router.patch("/{incident_id}", response_model=IncidentOut)
def update_incident(
    incident_id: str,
    body: IncidentUpdate,
    request: Request,
    principal: Principal = Depends(require_role("analyst")),
    session: Session = Depends(get_db),
) -> IncidentOut:
    incident = session.scalar(
        select(Incident).where(Incident.id == incident_id, Incident.tenant_id == principal.tenant_id)
    )
    if incident is None:
        raise ProblemError(404, "incident-not-found", "Not Found", detail="Unknown incident.")
    if body.status is not None:
        incident.status = body.status
        if body.status in ("resolved", "closed") and incident.resolved_at is None:
            incident.resolved_at = datetime.now(UTC)
    if body.severity is not None:
        incident.severity = body.severity
    if body.summary is not None:
        incident.summary = body.summary
    audit(
        session, request, principal, action="incident.update", resource_type="incident",
        resource_id=incident.id, detail={"status": incident.status},
    )
    session.commit()
    return IncidentOut.model_validate(incident)
