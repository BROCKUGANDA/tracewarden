"""Miner evaluation results for the current tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_scope
from tracewarden_api.models import AnalysisTask, EvaluationResult, MinerIdentity
from tracewarden_api.schemas.common import Page
from tracewarden_api.schemas.traces import EvaluationHistoryOut, EvaluationResultOut

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.get("", response_model=Page[EvaluationHistoryOut])
def list_evaluations(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    trace_record_id: str | None = None,
    benchmark_version_id: str | None = None,
) -> Page[EvaluationHistoryOut]:
    stmt = (
        select(EvaluationResult, MinerIdentity)
        .outerjoin(MinerIdentity, MinerIdentity.id == EvaluationResult.miner_id)
        .where(EvaluationResult.tenant_id == principal.tenant_id)
        .order_by(EvaluationResult.created_at.desc())
    )
    if trace_record_id is not None:
        stmt = stmt.join(
            AnalysisTask, AnalysisTask.id == EvaluationResult.analysis_task_id
        ).where(
            AnalysisTask.tenant_id == principal.tenant_id,
            AnalysisTask.trace_record_id == trace_record_id,
        )
    if benchmark_version_id is not None:
        stmt = stmt.where(EvaluationResult.benchmark_version_id == benchmark_version_id)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.execute(stmt.limit(limit).offset(offset)).all()
    items = [
        EvaluationHistoryOut(
            **EvaluationResultOut.model_validate(evaluation).model_dump(),
            miner_hotkey=miner.hotkey if miner is not None else None,
            miner_display_name=(miner.display_name or None) if miner is not None else None,
        )
        for evaluation, miner in rows
    ]
    return Page(items=items, total=total, limit=limit, offset=offset)
