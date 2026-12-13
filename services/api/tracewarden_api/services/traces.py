"""Trace ingestion: semantic validation and persistence."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from tracewarden_core import MinerResponse, Trace
from tracewarden_core.integrity import event_integrity_hash, verify_event_integrity_hash

from tracewarden_api.models import (
    Agent,
    Challenge,
    Environment,
    MinerIdentity,
    MinerResponseRecord,
    Project,
    TraceEventRecord,
    TraceRecord,
)
from tracewarden_api.problems import ProblemError


def _errors(exc: ValidationError) -> list[dict[str, Any]]:
    return [
        {"loc": list(e.get("loc", [])), "msg": e.get("msg", ""), "type": e.get("type", "")}
        for e in exc.errors()
    ]


def validate_trace_document(raw: dict[str, Any]) -> Trace:
    try:
        trace = Trace.model_validate(raw)
    except ValidationError as exc:
        raise ProblemError(
            422,
            "invalid-trace",
            "Invalid trace",
            detail="Trace failed schema validation.",
            extra={"errors": _errors(exc)},
        ) from exc
    mismatched = sorted({e.event_id for e in trace.events if e.trace_id != trace.trace_id})
    if mismatched:
        raise ProblemError(
            422,
            "invalid-trace",
            "Invalid trace",
            detail="Events reference a different trace_id than the trace.",
            extra={"errors": [{"loc": ["events"], "msg": f"mismatched trace_id: {mismatched}"}]},
        )
    return trace


def validate_miner_response(raw: dict[str, Any]) -> MinerResponse:
    try:
        return MinerResponse.model_validate(raw)
    except ValidationError as exc:
        raise ProblemError(
            422,
            "invalid-miner-response",
            "Invalid miner response",
            detail="Miner response failed schema validation.",
            extra={"errors": _errors(exc)},
        ) from exc


def _check_scope(
    session: Session,
    tenant_id: str,
    project_id: str | None,
    environment_id: str | None,
    agent_id: str | None = None,
) -> None:
    if agent_id is not None:
        agent = session.scalar(
            select(Agent).where(Agent.id == agent_id, Agent.tenant_id == tenant_id)
        )
        if agent is None:
            raise ProblemError(404, "agent-not-found", "Not Found", detail="Unknown agent.")
    if project_id is not None:
        project = session.scalar(
            select(Project).where(Project.id == project_id, Project.tenant_id == tenant_id)
        )
        if project is None:
            raise ProblemError(404, "project-not-found", "Not Found", detail="Unknown project.")
    if environment_id is not None:
        environment = session.scalar(
            select(Environment).where(
                Environment.id == environment_id, Environment.tenant_id == tenant_id
            )
        )
        if environment is None:
            raise ProblemError(
                404, "environment-not-found", "Not Found", detail="Unknown environment."
            )
        if project_id is not None and environment.project_id != project_id:
            raise ProblemError(
                422,
                "environment-project-mismatch",
                "Invalid scope",
                detail="Environment does not belong to the given project.",
            )


def validate_trace_scope(
    session: Session,
    *,
    tenant_id: str,
    project_id: str | None,
    environment_id: str | None,
    agent_id: str | None = None,
) -> None:
    """Validate tenant-owned scope before doing expensive ingestion work."""
    _check_scope(session, tenant_id, project_id, environment_id, agent_id)


def ingest_trace(
    session: Session,
    *,
    tenant_id: str,
    trace: Trace,
    response: MinerResponse | None,
    project_id: str | None,
    environment_id: str | None,
    agent_id: str | None = None,
) -> tuple[TraceRecord, MinerResponseRecord | None]:
    _check_scope(session, tenant_id, project_id, environment_id, agent_id=agent_id)

    for event in trace.events:
        if event.integrity_hash is None:
            event.integrity_hash = event_integrity_hash(event)
        elif not verify_event_integrity_hash(event):
            raise ProblemError(
                422,
                "invalid-event-integrity-hash",
                "Unprocessable Entity",
                detail=f"Event {event.event_id!r} has an integrity hash that does not match its contents.",
            )

    existing = session.scalar(
        select(TraceRecord).where(
            TraceRecord.tenant_id == tenant_id, TraceRecord.trace_id == trace.trace_id
        )
    )
    if existing is not None:
        raise ProblemError(
            409,
            "duplicate-trace",
            "Conflict",
            detail="A trace with this trace_id already exists for the tenant.",
        )

    now = datetime.now(UTC)
    record = TraceRecord(
        tenant_id=tenant_id,
        trace_id=trace.trace_id,
        schema_version=trace.schema_version,
        source_system=trace.source_system,
        project_id=project_id,
        environment_id=environment_id,
        agent_id=agent_id,
        submitted_at=trace.submitted_at,
        received_at=now,
        event_count=len(trace.events),
        payload=trace.model_dump(mode="json"),
    )
    session.add(record)
    session.flush()

    for event in trace.events:
        payload = event.model_dump(mode="json")
        session.add(
            TraceEventRecord(
                tenant_id=tenant_id,
                trace_record_id=record.id,
                event_id=event.event_id,
                parent_event_id=event.parent_event_id,
                timestamp=event.timestamp,
                actor=event.actor,
                action=event.action,
                tool=event.tool,
                resource=event.resource,
                permission_context=event.permission_context,
                execution_result=event.execution_result.value,
                source_system=event.source_system,
                integrity_hash=event.integrity_hash,
                data_classification=event.data_classification,
                payload=payload,
            )
        )

    response_record: MinerResponseRecord | None = None
    if response is not None:
        duplicate = session.scalar(
            select(MinerResponseRecord).where(
                MinerResponseRecord.tenant_id == tenant_id,
                MinerResponseRecord.response_id == response.response_id,
            )
        )
        if duplicate is not None:
            raise ProblemError(
                409,
                "duplicate-miner-response",
                "Conflict",
                detail="A miner response with this response_id already exists for the tenant.",
            )
        challenge = session.scalar(
            select(Challenge).where(
                Challenge.tenant_id == tenant_id,
                Challenge.challenge_ref == response.challenge_id,
            )
        )
        miner = session.scalar(
            select(MinerIdentity).where(
                MinerIdentity.tenant_id == tenant_id, MinerIdentity.hotkey == response.miner_hotkey
            )
        )
        if miner is None:
            miner = MinerIdentity(tenant_id=tenant_id, hotkey=response.miner_hotkey)
            session.add(miner)
            session.flush()
        response_record = MinerResponseRecord(
            tenant_id=tenant_id,
            response_id=response.response_id,
            challenge_id=challenge.id if challenge else None,
            miner_id=miner.id,
            hotkey=response.miner_hotkey,
            protocol_version=response.protocol_version,
            responded_at=response.responded_at,
            latency_ms=response.latency_ms,
            verdict=response.verdict.value,
            overall_confidence=response.overall_confidence,
            payload=response.model_dump(mode="json"),
        )
        session.add(response_record)
        session.flush()

    return record, response_record
