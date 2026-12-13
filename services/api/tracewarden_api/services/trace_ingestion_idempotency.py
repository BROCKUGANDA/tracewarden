"""Database-backed reservations for retry-safe adapter ingestion."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tracewarden_api.models import TraceIngestionIdempotency, TraceRecord
from tracewarden_api.problems import ProblemError
from tracewarden_api.schemas.traces import AdapterTraceIngestOut, TraceOut


@dataclass(frozen=True)
class IngestionReservation:
    id: str
    tenant_id: str
    idempotency_key: str
    lease_token: str
    created_at: datetime


def reserve_adapter_ingestion(
    session: Session,
    *,
    tenant_id: str,
    idempotency_key: str,
    request_fingerprint: str,
    lease_seconds: int,
) -> IngestionReservation | AdapterTraceIngestOut:
    """Reserve one tenant/key pair or return its committed result."""
    now = datetime.now(UTC)
    token = secrets.token_hex(32)
    existing = _find(session, tenant_id, idempotency_key)

    if existing is None:
        record = TraceIngestionIdempotency(
            tenant_id=tenant_id,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            status="pending",
            lease_token=token,
            lease_until=now + timedelta(seconds=lease_seconds),
            created_at=now,
            updated_at=now,
        )
        session.add(record)
        try:
            session.flush()
            session.commit()
        except IntegrityError:
            session.rollback()
            existing = _find(session, tenant_id, idempotency_key)
            if existing is None:
                raise
            return _handle_existing(
                session,
                existing,
                tenant_id=tenant_id,
                request_fingerprint=request_fingerprint,
                lease_token=token,
                lease_until=now + timedelta(seconds=lease_seconds),
                now=now,
            )
        return IngestionReservation(record.id, tenant_id, idempotency_key, token, now)

    return _handle_existing(
        session,
        existing,
        tenant_id=tenant_id,
        request_fingerprint=request_fingerprint,
        lease_token=token,
        lease_until=now + timedelta(seconds=lease_seconds),
        now=now,
    )


def _find(session: Session, tenant_id: str, idempotency_key: str):
    return session.scalar(
        select(TraceIngestionIdempotency).where(
            TraceIngestionIdempotency.tenant_id == tenant_id,
            TraceIngestionIdempotency.idempotency_key == idempotency_key,
        )
    )


def _handle_existing(
    session: Session,
    existing: TraceIngestionIdempotency,
    *,
    tenant_id: str,
    request_fingerprint: str,
    lease_token: str,
    lease_until: datetime,
    now: datetime,
) -> IngestionReservation | AdapterTraceIngestOut:
    if existing.request_fingerprint != request_fingerprint:
        raise ProblemError(
            409,
            "idempotency-conflict",
            "Conflict",
            detail="The idempotency key was already used with a different request.",
        )
    if existing.status == "completed":
        return _completed_result(session, existing, tenant_id)

    existing_lease_until = _as_utc(existing.lease_until) if existing.lease_until else None
    if existing.status == "pending" and existing_lease_until and existing_lease_until > now:
        raise _in_progress()

    result = session.execute(
        update(TraceIngestionIdempotency)
        .where(
            TraceIngestionIdempotency.id == existing.id,
            TraceIngestionIdempotency.tenant_id == tenant_id,
            TraceIngestionIdempotency.request_fingerprint == request_fingerprint,
            TraceIngestionIdempotency.status == existing.status,
            TraceIngestionIdempotency.lease_until == existing.lease_until
            if existing.lease_until is not None
            else TraceIngestionIdempotency.lease_until.is_(None),
        )
        .values(
            status="pending",
            lease_token=lease_token,
            lease_until=lease_until,
            last_error=None,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        session.rollback()
        raise _in_progress()
    session.commit()
    created_at = _as_utc(existing.created_at)
    return IngestionReservation(
        existing.id, tenant_id, existing.idempotency_key, lease_token, created_at
    )


def _completed_result(
    session: Session,
    reservation: TraceIngestionIdempotency,
    tenant_id: str,
) -> AdapterTraceIngestOut:
    if not reservation.trace_record_id or reservation.normalization_metadata is None:
        raise ProblemError(
            409,
            "idempotency-result-missing",
            "Conflict",
            detail="The completed adapter-ingestion result is incomplete.",
        )
    trace_record = session.scalar(
        select(TraceRecord).where(
            TraceRecord.id == reservation.trace_record_id,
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
        normalization=reservation.normalization_metadata,
        replayed=True,
    )


def extend_adapter_ingestion_lease(
    session: Session, reservation: IngestionReservation, lease_seconds: int
) -> bool:
    now = datetime.now(UTC)
    result = session.execute(
        update(TraceIngestionIdempotency)
        .where(
            TraceIngestionIdempotency.id == reservation.id,
            TraceIngestionIdempotency.tenant_id == reservation.tenant_id,
            TraceIngestionIdempotency.status == "pending",
            TraceIngestionIdempotency.lease_token == reservation.lease_token,
        )
        .values(lease_until=now + timedelta(seconds=lease_seconds), updated_at=now)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def complete_adapter_ingestion(
    session: Session,
    reservation: IngestionReservation,
    *,
    trace_record_id: str,
    normalization_metadata: dict,
) -> bool:
    now = datetime.now(UTC)
    result = session.execute(
        update(TraceIngestionIdempotency)
        .where(
            TraceIngestionIdempotency.id == reservation.id,
            TraceIngestionIdempotency.tenant_id == reservation.tenant_id,
            TraceIngestionIdempotency.status == "pending",
            TraceIngestionIdempotency.lease_token == reservation.lease_token,
        )
        .values(
            status="completed",
            lease_token=None,
            lease_until=None,
            last_error=None,
            trace_record_id=trace_record_id,
            normalization_metadata=normalization_metadata,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def fail_adapter_ingestion(
    session: Session, reservation: IngestionReservation, error_code: str
) -> bool:
    session.rollback()
    now = datetime.now(UTC)
    result = session.execute(
        update(TraceIngestionIdempotency)
        .where(
            TraceIngestionIdempotency.id == reservation.id,
            TraceIngestionIdempotency.tenant_id == reservation.tenant_id,
            TraceIngestionIdempotency.status == "pending",
            TraceIngestionIdempotency.lease_token == reservation.lease_token,
        )
        .values(
            status="failed",
            lease_token=None,
            lease_until=None,
            last_error=error_code[:256],
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 1:
        session.commit()
        return True
    session.rollback()
    return False


def _in_progress() -> ProblemError:
    return ProblemError(
        409,
        "ingestion-in-progress",
        "Conflict",
        detail="An identical adapter-ingestion request is still in progress; retry with the same idempotency key.",
    )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)