"""Remediation plans, replays and verification history for the current tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import (
    FindingRecord,
    Incident,
    RemediationPlan,
    ReplayRecord,
    VerificationRecord,
)
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.remediation import (
    PlanStatus,
    RemediationPlanCreate,
    RemediationPlanOut,
    ReplayRecordCreate,
    ReplayRecordOut,
    ReplayStatus,
    VerificationRecordCreate,
    VerificationRecordOut,
    VerificationStatus,
)

router = APIRouter(prefix="/remediation", tags=["remediation"])


def _check_references(
    session: Session,
    tenant_id: str,
    *,
    finding_id: str | None,
    incident_id: str | None,
) -> None:
    """Every referenced row must belong to the caller's tenant."""
    if finding_id is not None:
        finding = session.scalar(
            select(FindingRecord).where(
                FindingRecord.id == finding_id, FindingRecord.tenant_id == tenant_id
            )
        )
        if finding is None:
            raise ProblemError(404, "finding-not-found", "Not Found", detail="Unknown finding.")
    if incident_id is not None:
        incident = session.scalar(
            select(Incident).where(
                Incident.id == incident_id, Incident.tenant_id == tenant_id
            )
        )
        if incident is None:
            raise ProblemError(404, "incident-not-found", "Not Found", detail="Unknown incident.")


@router.get("/plans", response_model=list[RemediationPlanOut])
def list_plans(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    status: PlanStatus | None = Query(default=None),
) -> list[RemediationPlanOut]:
    stmt = select(RemediationPlan).where(RemediationPlan.tenant_id == principal.tenant_id)
    if status is not None:
        stmt = stmt.where(RemediationPlan.status == status)
    rows = session.scalars(stmt.order_by(RemediationPlan.created_at.desc())).all()
    return [RemediationPlanOut.model_validate(row) for row in rows]


@router.post("/plans", response_model=RemediationPlanOut, status_code=201)
def create_plan(
    body: RemediationPlanCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> RemediationPlanOut:
    _check_references(
        session, principal.tenant_id, finding_id=body.finding_id, incident_id=body.incident_id
    )
    plan = RemediationPlan(
        tenant_id=principal.tenant_id,
        finding_id=body.finding_id,
        incident_id=body.incident_id,
        title=body.title,
        status=body.status,
        priority=body.priority,
        steps=body.steps,
        detail=body.detail,
        due_at=body.due_at,
    )
    session.add(plan)
    audit(
        session, request, principal, action="remediation_plan.create",
        resource_type="remediation_plan", resource_id=plan.id,
        detail={"status": body.status},
    )
    session.commit()
    return RemediationPlanOut.model_validate(plan)


@router.get("/replays", response_model=list[ReplayRecordOut])
def list_replays(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    status: ReplayStatus | None = Query(default=None),
) -> list[ReplayRecordOut]:
    stmt = select(ReplayRecord).where(ReplayRecord.tenant_id == principal.tenant_id)
    if status is not None:
        stmt = stmt.where(ReplayRecord.status == status)
    rows = session.scalars(stmt.order_by(ReplayRecord.created_at.desc())).all()
    return [ReplayRecordOut.model_validate(row) for row in rows]


@router.post("/replays", response_model=ReplayRecordOut, status_code=201)
def create_replay(
    body: ReplayRecordCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> ReplayRecordOut:
    _check_references(
        session, principal.tenant_id, finding_id=body.finding_id, incident_id=body.incident_id
    )
    replay = ReplayRecord(
        tenant_id=principal.tenant_id,
        finding_id=body.finding_id,
        incident_id=body.incident_id,
        status=body.status,
        detail=body.detail,
    )
    session.add(replay)
    audit(
        session, request, principal, action="replay_record.create",
        resource_type="replay_record", resource_id=replay.id, detail={"status": body.status},
    )
    session.commit()
    return ReplayRecordOut.model_validate(replay)


@router.get("/verifications", response_model=list[VerificationRecordOut])
def list_verifications(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    status: VerificationStatus | None = Query(default=None),
) -> list[VerificationRecordOut]:
    stmt = select(VerificationRecord).where(
        VerificationRecord.tenant_id == principal.tenant_id
    )
    if status is not None:
        stmt = stmt.where(VerificationRecord.status == status)
    rows = session.scalars(stmt.order_by(VerificationRecord.created_at.desc())).all()
    return [VerificationRecordOut.model_validate(row) for row in rows]


@router.post("/verifications", response_model=VerificationRecordOut, status_code=201)
def create_verification(
    body: VerificationRecordCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> VerificationRecordOut:
    _check_references(
        session, principal.tenant_id, finding_id=body.finding_id, incident_id=body.incident_id
    )
    verification = VerificationRecord(
        tenant_id=principal.tenant_id,
        finding_id=body.finding_id,
        incident_id=body.incident_id,
        status=body.status,
        detail=body.detail,
    )
    session.add(verification)
    audit(
        session, request, principal, action="verification_record.create",
        resource_type="verification_record", resource_id=verification.id,
        detail={"status": body.status},
    )
    session.commit()
    return VerificationRecordOut.model_validate(verification)
