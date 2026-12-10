"""Findings, evidence and evaluation results."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_scope
from tracewarden_api.models import EvaluationResult, EvidenceReference, FindingRecord
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import paginate
from tracewarden_api.schemas.common import Page
from tracewarden_api.schemas.traces import (
    EvaluationResultOut,
    EvidenceRefOut,
    FindingDetailOut,
    FindingOut,
)

router = APIRouter(prefix="/findings", tags=["findings"])


def _tenant_finding(session: Session, tenant_id: str, finding_id: str) -> FindingRecord:
    finding = session.scalar(
        select(FindingRecord).where(
            FindingRecord.id == finding_id, FindingRecord.tenant_id == tenant_id
        )
    )
    if finding is None:
        raise ProblemError(404, "finding-not-found", "Not Found", detail="Unknown finding.")
    return finding


@router.get("", response_model=Page[FindingOut])
def list_findings(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    severity: str | None = None,
    trace_record_id: str | None = None,
) -> Page[FindingOut]:
    stmt = select(FindingRecord).where(FindingRecord.tenant_id == principal.tenant_id)
    if severity is not None:
        stmt = stmt.where(FindingRecord.severity == severity)
    if trace_record_id is not None:
        stmt = stmt.where(FindingRecord.trace_record_id == trace_record_id)
    stmt = stmt.order_by(FindingRecord.created_at.desc())
    return paginate(session, stmt, limit=limit, offset=offset, schema=FindingOut)


@router.get("/{finding_id}", response_model=FindingDetailOut)
def get_finding(
    finding_id: str,
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> FindingDetailOut:
    finding = _tenant_finding(session, principal.tenant_id, finding_id)
    evidence = session.scalars(
        select(EvidenceReference)
        .where(
            EvidenceReference.finding_id == finding.id,
            EvidenceReference.tenant_id == principal.tenant_id,
        )
        .order_by(EvidenceReference.created_at)
    ).all()
    base = FindingOut.model_validate(finding).model_dump()
    return FindingDetailOut(
        **base,
        evidence=[
            EvidenceRefOut(
                id=e.id,
                event_id=e.event_id,
                relationship=e.relationship,
                supporting=e.supporting,
                resolved=e.resolved,
            )
            for e in evidence
        ],
    )


@router.get("/{finding_id}/evaluations", response_model=list[EvaluationResultOut])
def list_finding_evaluations(
    finding_id: str,
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> list[EvaluationResultOut]:
    finding = _tenant_finding(session, principal.tenant_id, finding_id)
    stmt = select(EvaluationResult).where(
        EvaluationResult.tenant_id == principal.tenant_id,
        EvaluationResult.analysis_task_id == finding.analysis_task_id,
    )
    rows = session.scalars(stmt.order_by(EvaluationResult.created_at.desc())).all()
    return [EvaluationResultOut.model_validate(r) for r in rows]
