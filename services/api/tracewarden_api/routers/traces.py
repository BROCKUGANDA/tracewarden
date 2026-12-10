"""Trace ingestion and retrieval."""

from __future__ import annotations

import hashlib
import re

from fastapi import APIRouter, Depends, Query, Request
from fastapi import Header
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.orm import Session


from tracewarden_api.commercial.enforcement import enforce_quota
from tracewarden_api.config import Settings
from tracewarden_api.deps import (
    Principal,
    get_db,
    get_settings_dep,
    require_scope,
    require_role,
)
from tracewarden_api.models import (
    AnalysisTask,
    TraceEventRecord,
    TraceIngestionIdempotency,
    TraceRecord,
)
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit, paginate
from tracewarden_api.schemas.common import Page
from tracewarden_api.schemas.traces import (
    AdapterTraceIngestOut,
    AdapterTraceIngestRequest,
    AnalysisCreateRequest,
    AnalysisTaskOut,
    TraceDetailOut,
    TraceEventOut,
    TraceIngestRequest,
    TraceOut,
)
from tracewarden_api.services.analysis import create_task, run_task
from tracewarden_api.services.ingestion_gateway import (
    adapter_request_fingerprint,
    call_internal_ingestion,
    idempotency_locks,
)
from tracewarden_api.services.analytics import get_analytics
from tracewarden_api.services.analytics import get_analytics
from tracewarden_api.services.metering import record_usage
from tracewarden_api.services.traces import (
    ingest_trace,
    validate_miner_response,
    validate_trace_document,
)

router = APIRouter(prefix="/traces", tags=["traces"])

_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def _record_analytics(settings: Settings, tenant_id: str) -> None:
    """Best-effort analytics counter.

    The trace is already committed and the authoritative metering record
    lives in PostgreSQL (``record_usage``); an analytics-store outage must
    not turn a successful ingestion into a client-facing failure. Volume
    queries surface store errors as 503 instead of fabricating zeros.
    """
    try:
        get_analytics(settings).record_ingestion(tenant_id)
    except ProblemError:
        pass

def _existing_adapter_result(
    session: Session,
    *,
    tenant_id: str,
    idempotency_key: str,
    request_fingerprint: str,
) -> AdapterTraceIngestOut | None:
    existing = session.scalar(
        select(TraceIngestionIdempotency).where(
            TraceIngestionIdempotency.tenant_id == tenant_id,
            TraceIngestionIdempotency.idempotency_key == idempotency_key,
        )
    )
    if existing is None:
        return None
    if existing.request_fingerprint != request_fingerprint:
        raise ProblemError(
            409,
            "idempotency-conflict",
            "Conflict",
            detail="The idempotency key was already used with a different request.",
        )
    trace_record = session.scalar(
        select(TraceRecord).where(
            TraceRecord.id == existing.trace_record_id,
            TraceRecord.tenant_id == tenant_id,
        )
    )
    if trace_record is None:
        raise ProblemError(
            409,
            "idempotency-result-missing",
            "Conflict",
            detail="The previous adapter-ingestion result is no longer available.",
        )
    return AdapterTraceIngestOut(
        trace=TraceOut.model_validate(trace_record),
        normalization=existing.normalization_metadata,
        replayed=True,
    )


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
        agent_id=body.agent_id,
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
    _record_analytics(settings, principal.tenant_id)
    return TraceOut.model_validate(record)


@router.post("/adapters", response_model=AdapterTraceIngestOut, status_code=201)
def submit_adapter_trace(
    body: AdapterTraceIngestRequest,
    request: Request,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    principal: Principal = Depends(require_role("analyst")),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> AdapterTraceIngestOut:
    if not _IDEMPOTENCY_KEY.fullmatch(idempotency_key):
        raise ProblemError(
            400,
            "invalid-idempotency-key",
            "Bad Request",
            detail="Idempotency-Key must contain only ASCII letters, digits, dot, underscore, colon, or hyphen.",
        )

    request_data = body.model_dump(mode="json", exclude_none=True)
    request_fingerprint = adapter_request_fingerprint(request_data)
    lock_key = f"{principal.tenant_id}:{idempotency_key}"
    with idempotency_locks.hold(lock_key):
        replay = _existing_adapter_result(
            session,
            tenant_id=principal.tenant_id,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
        )
        if replay is not None:
            return replay

        enforce_quota(session, principal.tenant_id, "ingestions", settings=settings)
        submission_digest = hashlib.sha256(
            f"{principal.tenant_id}\0{idempotency_key}".encode("utf-8")
        ).hexdigest()[:32]
        # project/environment/agent linkage is API-side only; the ingestion
        # service rejects unknown envelope fields, so keep them out.
        envelope = {
            **{
                k: v
                for k, v in request_data.items()
                if k not in {"project_id", "environment_id", "agent_id"}
            },
            "idempotency_key": idempotency_key,
            "submission_id": f"sub_{submission_digest}",
        }
        normalized = call_internal_ingestion(settings, principal.tenant_id, envelope)
        trace = validate_trace_document(normalized["trace"])
        try:
            record, _ = ingest_trace(
                session,
                tenant_id=principal.tenant_id,
                trace=trace,
                response=None,
                project_id=body.project_id,
                environment_id=body.environment_id,
                agent_id=body.agent_id,
            )
            idempotency_record = TraceIngestionIdempotency(
                tenant_id=principal.tenant_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
                trace_record_id=record.id,
                normalization_metadata=normalized["normalization"],
            )
            session.add(idempotency_record)
            session.flush()
            record_usage(
                session,
                tenant_id=principal.tenant_id,
                event_key=f"trace.ingest-adapter:{idempotency_record.id}",
                metric="traces_ingested",
                resource_type="trace",
                resource_id=record.id,
            )
            audit(
                session,
                request,
                principal,
                action="trace.ingest_adapter",
                resource_type="trace",
                resource_id=record.id,
                detail={"adapter": body.adapter, "event_count": record.event_count},
            )
            session.commit()
            _record_analytics(settings, principal.tenant_id)
        except IntegrityError as exc:
            session.rollback()
            replay = _existing_adapter_result(
                session,
                tenant_id=principal.tenant_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if replay is not None:
                return replay
            raise ProblemError(
                409,
                "duplicate-trace",
                "Conflict",
                detail="A trace with this trace_id already exists for the tenant.",
            ) from exc

    return AdapterTraceIngestOut(
        trace=TraceOut.model_validate(record),
        normalization=normalized["normalization"],
        replayed=False,
    )


@router.get("", response_model=Page[TraceOut])
def list_traces(
    principal: Principal = Depends(require_scope()),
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
    principal: Principal = Depends(require_scope()),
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
    principal: Principal = Depends(require_scope()),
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
