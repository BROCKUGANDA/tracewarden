"""Trace ingestion and retrieval."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session


from tracewarden_api.commercial.enforcement import enforce_quota
from tracewarden_api.config import Settings
from tracewarden_api.deps import (
    Principal,
    get_db,
    get_principal,
    get_settings_dep,
    require_role,
)
from tracewarden_api.models import AnalysisTask, TraceEventRecord, TraceRecord
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit, paginate
from tracewarden_api.schemas.common import Page
from tracewarden_api.schemas.traces import (
    AnalysisCreateRequest,
    AnalysisTaskOut,
    TraceDetailOut,
    TraceEventOut,
    TraceIngestRequest,
    TraceOut,
)
from tracewarden_api.services.analysis import create_task, run_task
from tracewarden_api.services.metering import record_usage
from tracewarden_api.services.traces import (
    ingest_trace,
    validate_miner_response,
    validate_trace_document,
)

router = APIRouter(prefix="/traces", tags=["traces"])


@router.post("", response_model=TraceOut, status_code=201)
def submit_trace(
    body: TraceIngestRequest,
    request: Request,
    principal: Principal = Depends(require_role("analyst")),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> TraceOut:
    enforce_quota(session, principal.tenant_id, "ingestions", settings=settings)
    trace = validate_trace_document(body.trace)
    response = validate_miner_response(body.miner_response) if body.miner_response else None
    record, _ = ingest_trace(
        session,
        tenant_id=principal.tenant_id,
        trace=trace,
        response=response,
        project_id=body.project_id,
        environment_id=body.environment_id,
    )
    record_usage(
        session,
        tenant_id=principal.tenant_id,
        event_key=f"trace.ingest:{record.id}",
        metric="traces_ingested",
        resource_type="trace",
        resource_id=record.id,
    )
    audit(
        session, request, principal, action="trace.ingest", resource_type="trace",
        resource_id=record.id, detail={"event_count": record.event_count},
    )
    session.commit()
    return TraceOut.model_validate(record)


@router.get("", response_model=Page[TraceOut])
def list_traces(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    project_id: str | None = None,
) -> Page[TraceOut]:
    stmt = select(TraceRecord).where(TraceRecord.tenant_id == principal.tenant_id)
    if project_id is not None:
        stmt = stmt.where(TraceRecord.project_id == project_id)
    stmt = stmt.order_by(TraceRecord.created_at.desc())
    return paginate(session, stmt, limit=limit, offset=offset, schema=TraceOut)


@router.get("/{trace_record_id}", response_model=TraceDetailOut)
def get_trace(
    trace_record_id: str,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_db),
) -> TraceDetailOut:
    record = session.scalar(
        select(TraceRecord).where(
            TraceRecord.id == trace_record_id, TraceRecord.tenant_id == principal.tenant_id
        )
    )
    if record is None:
        raise ProblemError(404, "trace-not-found", "Not Found", detail="Unknown trace.")
    events = session.scalars(
        select(TraceEventRecord)
        .where(TraceEventRecord.trace_record_id == record.id)
        .order_by(TraceEventRecord.timestamp)
    ).all()
    base = TraceOut.model_validate(record).model_dump()
    return TraceDetailOut(
        **base,
        events=[
            TraceEventOut(
                event_id=e.event_id,
                parent_event_id=e.parent_event_id,
                timestamp=e.timestamp,
                actor=e.actor,
                action=e.action,
                tool=e.tool,
                resource=e.resource,
                execution_result=e.execution_result,
                source_system=e.source_system,
                data_classification=e.data_classification,
            )
            for e in events
        ],
    )


@router.post("/analysis", response_model=AnalysisTaskOut, status_code=201)
def start_analysis(
    body: AnalysisCreateRequest,
    request: Request,
    principal: Principal = Depends(require_role("analyst")),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> AnalysisTaskOut:
    enforce_quota(session, principal.tenant_id, "analyses", settings=settings)
    task = create_task(
        session,
        tenant_id=principal.tenant_id,
        trace_record_id=body.trace_record_id,
        miner_response_id=body.miner_response_id,
        backend=body.backend,
        user_id=principal.user.id,
    )
    run_task(session, task)
    record_usage(
        session,
        tenant_id=principal.tenant_id,
        event_key=f"analysis.run:{task.id}",
        metric="analysis_runs",
        resource_type="analysis_task",
        resource_id=task.id,
    )
    audit(
        session, request, principal, action="analysis.start", resource_type="analysis_task",
        resource_id=task.id, detail={"status": task.status},
    )
    session.commit()
    return AnalysisTaskOut.model_validate(task)


@router.get("/analysis/{task_id}", response_model=AnalysisTaskOut)
def get_analysis(
    task_id: str,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_db),
) -> AnalysisTaskOut:
    task = session.scalar(
        select(AnalysisTask).where(
            AnalysisTask.id == task_id, AnalysisTask.tenant_id == principal.tenant_id
        )
    )
    if task is None:
        raise ProblemError(404, "analysis-not-found", "Not Found", detail="Unknown analysis task.")
    return AnalysisTaskOut.model_validate(task)
