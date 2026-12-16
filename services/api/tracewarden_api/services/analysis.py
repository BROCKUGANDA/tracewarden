"""Analysis task execution and lifecycle."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session
from tracewarden_core import (
    MinerResponse,
    ScoreComponents,
    ScoringWeights,
    Trace,
    composite_score,
)

from tracewarden_api.analysis import AnalysisBackend, get_backend
from tracewarden_api.commercial import webhooks as webhook_events
from tracewarden_api.models import (
    AnalysisTask,
    EvaluationResult,
    EvidenceReference,
    FindingRecord,
    MinerResponseRecord,
    TraceRecord,
)
from tracewarden_api.problems import ProblemError

TERMINAL_STATUSES = frozenset({"succeeded", "failed"})


def create_task(
    session: Session,
    *,
    tenant_id: str,
    trace_record_id: str,
    miner_response_id: str | None,
    backend: str,
    user_id: str | None,
) -> AnalysisTask:
    trace = session.scalar(
        select(TraceRecord).where(
            TraceRecord.id == trace_record_id, TraceRecord.tenant_id == tenant_id
        )
    )
    if trace is None:
        raise ProblemError(404, "trace-not-found", "Not Found", detail="Unknown trace.")
    if miner_response_id is not None:
        response = session.scalar(
            select(MinerResponseRecord).where(
                MinerResponseRecord.id == miner_response_id,
                MinerResponseRecord.tenant_id == tenant_id,
            )
        )
        if response is None:
            raise ProblemError(
                404, "miner-response-not-found", "Not Found", detail="Unknown miner response."
            )
    try:
        get_backend(backend)
    except LookupError:
        raise ProblemError(
            422, "unknown-backend", "Invalid analysis backend", detail=f"Unknown backend: {backend}."
        ) from None

    task = AnalysisTask(
        tenant_id=tenant_id,
        trace_record_id=trace_record_id,
        miner_response_id=miner_response_id,
        backend=backend,
        status="queued",
        requested_by_user_id=user_id,
    )
    session.add(task)
    session.flush()
    return task


def _load(record: TraceRecord) -> Trace:
    return Trace.model_validate(record.payload)


def _load_response(record: MinerResponseRecord) -> MinerResponse:
    return MinerResponse.model_validate(record.payload)


def run_task(session: Session, task: AnalysisTask, backend: AnalysisBackend | None = None) -> None:
    """Execute a queued task synchronously and persist its results."""
    if task.status in TERMINAL_STATUSES:
        raise ProblemError(409, "task-not-runnable", "Conflict", detail="Task already finished.")
    trace_record = session.get(TraceRecord, task.trace_record_id)
    if trace_record is None or trace_record.tenant_id != task.tenant_id:
        raise ProblemError(404, "trace-not-found", "Not Found", detail="Unknown trace.")
    if task.miner_response_id is None:
        raise ProblemError(
            422,
            "missing-miner-response",
            "Invalid analysis",
            detail="Analysis requires a miner response.",
        )
    response_record = session.get(MinerResponseRecord, task.miner_response_id)
    if response_record is None or response_record.tenant_id != task.tenant_id:
        raise ProblemError(
            404, "miner-response-not-found", "Not Found", detail="Unknown miner response."
        )

    backend = backend or get_backend(task.backend)
    task.status = "running"
    task.started_at = datetime.now(UTC)
    session.flush()

    try:
        trace = _load(trace_record)
        response = _load_response(response_record)
        outcome = backend.analyze(trace, response)
    except Exception as exc:
        task.status = "failed"
        task.error_code = "analysis-error"
        task.error_detail = str(exc)[:1000]
        task.completed_at = datetime.now(UTC)
        session.flush()
        webhook_events.emit_event(
            session,
            tenant_id=task.tenant_id,
            event_type="analysis.completed",
            event_key=f"analysis.completed:{task.id}",
            payload={
                "analysis_task_id": task.id,
                "trace_record_id": trace_record.id,
                "status": "failed",
                "error_code": task.error_code,
            },
            resource_type="analysis_task",
            resource_id=task.id,
        )
        return

    for finding_outcome in outcome.findings:
        source = next(f for f in response.findings if f.finding_id == finding_outcome.finding_id)
        finding = FindingRecord(
            tenant_id=task.tenant_id,
            finding_ref=f"{response.response_id}:{source.finding_id}",
            trace_record_id=trace_record.id,
            analysis_task_id=task.id,
            miner_response_id=response_record.id,
            category=source.category,
            severity=source.severity.value,
            confidence=source.confidence,
            verification_status=finding_outcome.status,
            summary=source.summary,
            policy_reference=source.policy_reference,
            recommended_action=source.recommended_action,
        )
        session.add(finding)
        session.flush()
        if source.severity.value in {"high", "critical"}:
            from tracewarden_api.services.notifications import notify

            notify(
                session,
                task.tenant_id,
                kind="finding.high_severity",
                title=f"{source.severity.value} finding: {source.category}",
                body=source.summary,
                dedupe_key=f"finding:{finding.id}",
            )
            webhook_events.emit_event(
                session,
                tenant_id=task.tenant_id,
                event_type="finding.high_severity",
                event_key=f"finding.high_severity:{finding.id}",
                payload={
                    "finding_id": finding.id,
                    "trace_record_id": trace_record.id,
                    "category": finding.category,
                    "severity": finding.severity,
                },
                resource_type="finding",
                resource_id=finding.id,
            )
        event_ids = trace.event_ids()
        for ref in source.evidence:
            session.add(
                EvidenceReference(
                    tenant_id=task.tenant_id,
                    finding_id=finding.id,
                    event_id=ref.event_id,
                    relationship=ref.relationship,
                    supporting=ref.supporting,
                    resolved=ref.event_id in event_ids,
                )
            )

    # Evidence-only mode: the API backend verifies evidence against the trace
    # but has no ground truth, so remediation/calibration/latency cannot be
    # computed here. Those zeros are disclosed in component_basis and the
    # composite must not be read as a miner ranking score (that is the
    # validator's full six-component evaluation).
    components = ScoreComponents(
        detection=outcome.score,
        evidence=outcome.score,
        remediation=0.0,
        calibration=0.0,
        false_positive=1.0,
        latency_reliability=0.0,
    )
    evaluation = EvaluationResult(
        tenant_id=task.tenant_id,
        analysis_task_id=task.id,
        miner_response_id=response_record.id,
        miner_id=response_record.miner_id,
        evidence_score=outcome.score,
        composite=composite_score(components, ScoringWeights()),
        details={
            **outcome.summary(),
            "components": components.model_dump(),
            "scoring_mode": "evidence_only",
            "component_basis": {
                "remediation": "unavailable_without_ground_truth",
                "calibration": "unavailable_without_ground_truth",
                "latency_reliability": "unavailable_without_ground_truth",
            },
        },
    )
    session.add(evaluation)

    task.status = "succeeded"
    task.completed_at = datetime.now(UTC)
    task.result_summary = outcome.summary()
    session.flush()
    webhook_events.emit_event(
        session,
        tenant_id=task.tenant_id,
        event_type="analysis.completed",
        event_key=f"analysis.completed:{task.id}",
        payload={
            "analysis_task_id": task.id,
            "trace_record_id": trace_record.id,
            "status": "succeeded",
            "finding_count": len(outcome.findings),
        },
        resource_type="analysis_task",
        resource_id=task.id,
    )
