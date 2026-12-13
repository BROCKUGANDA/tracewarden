"""Retryable, provider-idempotent delivery for the transactional email outbox."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx
from sqlalchemy import and_, or_, select, update


class EmailDeliveryError(Exception):
    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class EmailTransport(Protocol):
    def send(self, payload: dict[str, Any], idempotency_key: str) -> str: ...


class ResendEmailTransport:
    def __init__(self, api_key: str, *, timeout_seconds: float = 10.0) -> None:
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds

    def send(self, payload: dict[str, Any], idempotency_key: str) -> str:
        try:
            with httpx.Client(
                timeout=self._timeout_seconds,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = client.post(
                    "https://api.resend.com/emails",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Idempotency-Key": idempotency_key,
                    },
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            raise EmailDeliveryError(
                f"Resend HTTP {status}", retryable=status in {408, 425, 429} or status >= 500
            ) from exc
        except httpx.TransportError as exc:
            raise EmailDeliveryError(type(exc).__name__, retryable=True) from exc
        try:
            body = response.json()
        except ValueError as exc:
            raise EmailDeliveryError(
                "Resend returned invalid JSON", retryable=True
            ) from exc
        email_id = body.get("id") if isinstance(body, dict) else None
        if not isinstance(email_id, str) or not email_id.strip():
            raise EmailDeliveryError(
                "Resend response did not include an email identifier", retryable=True
            )
        return email_id


def process_due_emails(
    session_factory,
    *,
    transport: EmailTransport,
    now: datetime | None = None,
    retry_delay: Callable[[int], float] | None = None,
    max_attempts: int = 5,
    batch_size: int = 20,
    lease_seconds: int = 120,
    sender: str | None = None,
    reply_to: str | None = None,
) -> int:
    """Claim due rows atomically and deliver each at most once per retry key."""
    from tracewarden_api.models import EmailOutbox

    current_time = now or datetime.now(UTC)
    retry_delay = retry_delay or (
        lambda attempt: min(3600.0, 15.0 * 2 ** max(0, attempt - 1))
    )
    claimable = or_(
        and_(EmailOutbox.status == "pending", EmailOutbox.available_at <= current_time),
        and_(
            EmailOutbox.status == "sending",
            or_(EmailOutbox.lease_until.is_(None), EmailOutbox.lease_until <= current_time),
        ),
    )
    with session_factory() as session:
        ids = session.scalars(
            select(EmailOutbox.id)
            .where(claimable)
            .order_by(EmailOutbox.created_at)
            .limit(batch_size)
        ).all()

    processed = 0
    for row_id in ids:
        with session_factory() as session:
            claim = session.execute(
                update(EmailOutbox)
                .where(EmailOutbox.id == row_id, claimable)
                .values(
                    status="sending",
                    attempt_count=EmailOutbox.attempt_count + 1,
                    lease_until=current_time + timedelta(seconds=lease_seconds),
                )
            )
            if claim.rowcount != 1:
                session.rollback()
                continue
            session.commit()
            row = session.get(EmailOutbox, row_id)
            if row is None:
                continue
            from tracewarden_api.services.email import filter_recipients_by_preference

            if not filter_recipients_by_preference(
                session, row.tenant_id, row.kind, [row.recipient]
            ):
                suppressed = session.execute(
                    update(EmailOutbox)
                    .where(
                        EmailOutbox.id == row_id,
                        EmailOutbox.status == "sending",
                        EmailOutbox.attempt_count == row.attempt_count,
                    )
                    .values(
                        status="suppressed",
                        html_body="",
                        text_body="",
                        lease_until=None,
                    )
                    .execution_options(synchronize_session=False)
                )
                session.commit()
                if suppressed.rowcount == 1:
                    processed += 1
                continue
            payload = {
                "from": sender or _sender_for_outbox(),
                "to": [row.recipient],
                "subject": row.subject,
                "html": row.html_body,
                "text": row.text_body,
            }
            if reply_to:
                payload["reply_to"] = reply_to
            idempotency_key = row.idempotency_key
            attempt_count = row.attempt_count
            kind = row.kind

        try:
            provider_email_id = transport.send(payload, idempotency_key)
            if not isinstance(provider_email_id, str) or not provider_email_id.strip():
                raise EmailDeliveryError(
                    "email provider response did not include an identifier", retryable=True
                )
        except EmailDeliveryError as exc:
            _record_failure(
                session_factory,
                row_id,
                attempt_count=attempt_count,
                max_attempts=max_attempts,
                error=str(exc),
                retryable=exc.retryable,
                delay_seconds=retry_delay(attempt_count),
                now=current_time,
            )
        except Exception as exc:  # noqa: BLE001 - malformed rows must not stop the batch
            _record_failure(
                session_factory,
                row_id,
                attempt_count=attempt_count,
                max_attempts=max_attempts,
                error=type(exc).__name__,
                retryable=False,
                delay_seconds=0,
                now=current_time,
            )
        else:
            with session_factory() as session:
                delivered = session.execute(
                    update(EmailOutbox)
                    .where(
                        EmailOutbox.id == row_id,
                        EmailOutbox.status == "sending",
                        EmailOutbox.attempt_count == attempt_count,
                    )
                    .values(
                        status="delivered",
                        sent_at=current_time,
                        provider_email_id=provider_email_id[:128],
                        html_body="",
                        text_body="",
                        lease_until=None,
                        last_error=None,
                    )
                    .execution_options(synchronize_session=False)
                )
                if delivered.rowcount == 1:
                    session.commit()
                else:
                    session.rollback()
        processed += 1
    return processed


def _sender_for_outbox() -> str:
    from tracewarden_api.services.email import get_settings

    return get_settings().email_from


def _record_failure(
    session_factory,
    row_id: str,
    *,
    attempt_count: int,
    max_attempts: int,
    error: str,
    retryable: bool,
    delay_seconds: float,
    now: datetime,
) -> None:
    from tracewarden_api.models import EmailOutbox

    with session_factory() as session:
        should_retry = retryable and attempt_count < max_attempts
        result = session.execute(
            update(EmailOutbox)
            .where(
                EmailOutbox.id == row_id,
                EmailOutbox.status == "sending",
                EmailOutbox.attempt_count == attempt_count,
            )
            .values(
                status="pending" if should_retry else "dead_lettered",
                available_at=now + timedelta(seconds=max(0.0, delay_seconds)),
                lease_until=None,
                last_error=error[:256],
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 1:
            session.commit()
        else:
            session.rollback()


__all__ = ["EmailDeliveryError", "EmailTransport", "ResendEmailTransport", "process_due_emails"]