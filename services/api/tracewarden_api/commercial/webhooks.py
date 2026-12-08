"""Signed, idempotent webhook delivery with retries and a dead-letter queue.

Event catalog (the ``event_type`` values tenants can subscribe to):
``analysis.completed``, ``finding.high_severity``, ``incident.critical``,
``verification.failed``, ``miner.unavailable``, ``network.degraded``,
``policy.violation``. ``subscription.*`` events are also emitted for billing.

Signing: the ``X-Tracewarden-Signature`` header is
``t=<unix>,v1=<hex HMAC-SHA256(secret, "<t>.<body>")>`` - the same scheme the
payment provider webhooks use. ``X-Tracewarden-Idempotency-Key`` is stable per
(event, endpoint), and ``X-Tracewarden-Event-Id`` identifies the event, so a
receiver can deduplicate retries and reject replays.

Delivery retries with exponential backoff (``BACKOFF_BASE_SECONDS * 2**n``,
capped at ``BACKOFF_MAX_SECONDS``) up to ``max_attempts``; after that the
delivery is dead-lettered (``status='dead_lettered'``).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.models import (
    WebhookDelivery,
    WebhookDeliveryAttempt,
    WebhookEndpoint,
    WebhookEvent,
)
from tracewarden_api.problems import ProblemError

EVENT_CATALOG: dict[str, str] = {
    "analysis.completed": "A trace analysis finished.",
    "finding.high_severity": "A high- or critical-severity finding was recorded.",
    "incident.critical": "A critical incident was opened.",
    "verification.failed": "Evidence verification failed for a finding.",
    "miner.unavailable": "A miner endpoint stopped responding.",
    "network.degraded": "Subnet or network health degraded.",
    "policy.violation": "A tenant policy was violated.",
    "subscription.payment_failed": "A subscription payment failed.",
    "subscription.canceled": "A subscription was canceled.",
    "subscription.activated": "A subscription became active.",
}

BACKOFF_BASE_SECONDS = 30
BACKOFF_MAX_SECONDS = 3600
DEFAULT_MAX_ATTEMPTS = 5
SIGNATURE_HEADER = "X-Tracewarden-Signature"
IDEMPOTENCY_HEADER = "X-Tracewarden-Idempotency-Key"
EVENT_HEADER = "X-Tracewarden-Event-Id"
DEFAULT_TOLERANCE_SECONDS = 300


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def generate_secret() -> str:
    return f"whsec_{secrets.token_urlsafe(32)}"


def sign_webhook(secret: str, timestamp: int, body: bytes) -> str:
    signed = f"{timestamp}.".encode() + body
    digest = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify_webhook_signature(
    secret: str,
    header: str,
    body: bytes,
    *,
    tolerance_seconds: int = DEFAULT_TOLERANCE_SECONDS,
    now: int | None = None,
) -> bool:
    """True iff the header carries a valid, fresh signature for ``body``.

    Rejects tampered payloads (HMAC mismatch) and replayed deliveries (a
    timestamp outside the tolerance window).
    """
    timestamp: int | None = None
    signatures: list[str] = []
    for part in header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t":
            try:
                timestamp = int(value)
            except ValueError:
                return False
        elif key == "v1":
            signatures.append(value)
    if timestamp is None or not signatures:
        return False
    current = now if now is not None else int(time.time())
    if tolerance_seconds and abs(current - timestamp) > tolerance_seconds:
        return False
    expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    expected_hex = expected.hexdigest()
    return any(hmac.compare_digest(expected_hex, sig) for sig in signatures)


@dataclass(frozen=True)
class DeliveryRequest:
    url: str
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True)
class DeliveryResponse:
    status_code: int
    body: str = ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300


class WebhookTransport(Protocol):
    """Performs one HTTP attempt. ``status_code`` 0 means a connection error."""

    def send(self, request: DeliveryRequest, *, timeout: float = 10.0) -> DeliveryResponse: ...


class LocalTransport:
    """In-memory transport for tests: scripted responses per URL."""

    def __init__(self, responses: dict[str, list[int]] | None = None) -> None:
        self._responses = {url: list(codes) for url, codes in (responses or {}).items()}
        self.requests: list[DeliveryRequest] = []

    def send(self, request: DeliveryRequest, *, timeout: float = 10.0) -> DeliveryResponse:
        self.requests.append(request)
        queue = self._responses.get(request.url, [200])
        code = queue.pop(0) if len(queue) > 1 else (queue[0] if queue else 200)
        if code == 0:
            return DeliveryResponse(status_code=0, body="connection refused")
        return DeliveryResponse(status_code=code, body="ok" if code < 300 else "error")


def backoff_seconds(attempt: int) -> int:
    """Delay before the next attempt, after ``attempt`` failures (1-based)."""
    return min(BACKOFF_BASE_SECONDS * (2 ** (attempt - 1)), BACKOFF_MAX_SECONDS)


# --- endpoint management ---------------------------------------------------


def create_endpoint(
    session: Session,
    *,
    tenant_id: str,
    url: str,
    events: list[str],
    description: str = "",
    is_active: bool = True,
) -> tuple[WebhookEndpoint, str]:
    """Create an endpoint; returns (endpoint, plaintext secret shown once)."""
    unknown = sorted(set(events) - set(EVENT_CATALOG))
    if unknown:
        raise ProblemError(
            422,
            "unknown-event",
            "Invalid event",
            detail=f"Unknown event types: {unknown}",
            extra={"known_events": sorted(EVENT_CATALOG)},
        )
    secret = generate_secret()
    endpoint = WebhookEndpoint(
        tenant_id=tenant_id,
        url=url,
        description=description,
        events=sorted(set(events)),
        is_active=is_active,
        secret_hash=hash_secret(secret),
        secret_prefix=secret[:12],
    )
    session.add(endpoint)
    session.flush()
    return endpoint, secret


def rotate_secret(
    session: Session, endpoint: WebhookEndpoint, *, now: datetime | None = None
) -> str:
    secret = generate_secret()
    endpoint.secret_hash = hash_secret(secret)
    endpoint.secret_prefix = secret[:12]
    endpoint.secret_rotated_at = now or datetime.now(UTC)
    session.flush()
    return secret


def subscribe(
    session: Session,
    endpoint: WebhookEndpoint,
    *,
    events: list[str] | None = None,
    url: str | None = None,
    is_active: bool | None = None,
    description: str | None = None,
) -> WebhookEndpoint:
    if events is not None:
        unknown = sorted(set(events) - set(EVENT_CATALOG))
        if unknown:
            raise ProblemError(
                422, "unknown-event", "Invalid event", detail=f"Unknown event types: {unknown}"
            )
        endpoint.events = sorted(set(events))
    if url is not None:
        endpoint.url = url
    if is_active is not None:
        endpoint.is_active = is_active
    if description is not None:
        endpoint.description = description
    session.flush()
    return endpoint


def list_endpoints(session: Session, tenant_id: str) -> list[WebhookEndpoint]:
    return list(
        session.scalars(
            select(WebhookEndpoint)
            .where(WebhookEndpoint.tenant_id == tenant_id)
            .order_by(WebhookEndpoint.created_at.desc())
        ).all()
    )


# --- event emission and delivery -------------------------------------------


def emit_event(
    session: Session,
    *,
    tenant_id: str,
    event_type: str,
    event_key: str,
    payload: dict[str, Any] | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    now: datetime | None = None,
) -> tuple[WebhookEvent, list[WebhookDelivery], bool]:
    """Record an event once (by ``event_key``) and plan deliveries to subscribers.

    Returns (event, new_deliveries, created). A replay returns no new deliveries.
    """
    if event_type not in EVENT_CATALOG:
        raise ProblemError(422, "unknown-event", "Invalid event", detail=event_type)
    existing = session.scalar(
        select(WebhookEvent).where(
            WebhookEvent.tenant_id == tenant_id, WebhookEvent.event_key == event_key
        )
    )
    if existing is not None:
        return existing, [], False
    event = WebhookEvent(
        tenant_id=tenant_id,
        event_key=event_key,
        event_type=event_type,
        payload=payload or {},
        resource_type=resource_type,
        resource_id=resource_id,
    )
    session.add(event)
    session.flush()
    endpoints = session.scalars(
        select(WebhookEndpoint).where(
            WebhookEndpoint.tenant_id == tenant_id, WebhookEndpoint.is_active.is_(True)
        )
    ).all()
    deliveries: list[WebhookDelivery] = []
    for endpoint in endpoints:
        if event_type not in (endpoint.events or []):
            continue
        deliveries.append(
            WebhookDelivery(
                tenant_id=tenant_id,
                endpoint_id=endpoint.id,
                event_id=event.id,
                event_type=event_type,
                idempotency_key=f"{event.id}:{endpoint.id}",
                status="pending",
                max_attempts=DEFAULT_MAX_ATTEMPTS,
                next_attempt_at=now or datetime.now(UTC),
            )
        )
    session.add_all(deliveries)
    session.flush()
    return event, deliveries, True


def _event_body(event: WebhookEvent) -> bytes:
    return json.dumps(
        {
            "id": event.id,
            "type": event.event_type,
            "created": event.created_at.isoformat(),
            "resource": {"type": event.resource_type, "id": event.resource_id},
            "data": event.payload,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def build_request(delivery: WebhookDelivery, endpoint: WebhookEndpoint, event: WebhookEvent, secret: str, *, now: int) -> DeliveryRequest:
    body = _event_body(event)
    return DeliveryRequest(
        url=endpoint.url,
        headers={
            "Content-Type": "application/json",
            SIGNATURE_HEADER: sign_webhook(secret, now, body),
            IDEMPOTENCY_HEADER: delivery.idempotency_key,
            EVENT_HEADER: event.id,
            "X-Tracewarden-Event-Type": event.event_type,
        },
        body=body,
    )


def attempt_delivery(
    session: Session,
    *,
    delivery: WebhookDelivery,
    endpoint: WebhookEndpoint,
    event: WebhookEvent,
    secret: str,
    transport: WebhookTransport,
    now: datetime | None = None,
) -> WebhookDeliveryAttempt:
    """Send one attempt and record it, scheduling the retry or dead-letter.

    ``secret`` is the plaintext signing secret, available at emission time in
    the same process. In production the secret is held in a KMS and fetched by
    endpoint id; the DB stores only its hash.
    """
    moment = now or datetime.now(UTC)
    request = build_request(delivery, endpoint, event, secret, now=int(moment.timestamp()))
    started = time.monotonic()
    try:
        response = transport.send(request)
        status_code, error = response.status_code, None if response.ok else response.body[:500]
    except Exception as exc:  # transport failure == failed attempt
        status_code, error = 0, str(exc)[:500]
    duration_ms = int((time.monotonic() - started) * 1000)
    success = status_code is not None and 200 <= status_code < 300

    delivery.attempt_count += 1
    delivery.last_attempt_at = moment
    delivery.last_status_code = status_code
    delivery.last_error = error
    attempt = WebhookDeliveryAttempt(
        tenant_id=delivery.tenant_id,
        delivery_id=delivery.id,
        attempt_number=delivery.attempt_count,
        status_code=status_code,
        success=success,
        error=error,
        duration_ms=duration_ms,
        request_signature=request.headers[SIGNATURE_HEADER],
    )
    session.add(attempt)
    if success:
        delivery.status = "delivered"
        delivery.delivered_at = moment
        delivery.next_attempt_at = None
    elif delivery.attempt_count >= delivery.max_attempts:
        delivery.status = "dead_lettered"
        delivery.dead_lettered_at = moment
        delivery.next_attempt_at = None
    else:
        delivery.status = "retrying"
        delivery.next_attempt_at = moment + timedelta(
            seconds=backoff_seconds(delivery.attempt_count)
        )
    session.flush()
    return attempt


def due_deliveries(
    session: Session, tenant_id: str, *, now: datetime, limit: int = 100
) -> list[WebhookDelivery]:
    return list(
        session.scalars(
            select(WebhookDelivery)
            .where(
                WebhookDelivery.tenant_id == tenant_id,
                WebhookDelivery.status.in_(("pending", "retrying")),
                WebhookDelivery.next_attempt_at <= now,
            )
            .order_by(WebhookDelivery.next_attempt_at)
            .limit(limit)
        ).all()
    )


def delivery_history(session: Session, tenant_id: str, *, limit: int = 50) -> list[WebhookDelivery]:
    return list(
        session.scalars(
            select(WebhookDelivery)
            .where(WebhookDelivery.tenant_id == tenant_id)
            .order_by(WebhookDelivery.created_at.desc())
            .limit(limit)
        ).all()
    )


def dead_letters(session: Session, tenant_id: str) -> list[WebhookDelivery]:
    return list(
        session.scalars(
            select(WebhookDelivery)
            .where(
                WebhookDelivery.tenant_id == tenant_id,
                WebhookDelivery.status == "dead_lettered",
            )
            .order_by(WebhookDelivery.dead_lettered_at.desc())
        ).all()
    )


def replay_dead_letter(
    session: Session, delivery: WebhookDelivery, *, now: datetime | None = None
) -> WebhookDelivery:
    """Put a dead-lettered delivery back in the queue with fresh attempts."""
    if delivery.status != "dead_lettered":
        raise ProblemError(409, "not-dead-lettered", "Conflict", detail="Delivery is not dead.")
    delivery.status = "pending"
    delivery.attempt_count = 0
    delivery.dead_lettered_at = None
    delivery.next_attempt_at = now or datetime.now(UTC)
    session.flush()
    return delivery


__all__ = [
    "BACKOFF_BASE_SECONDS",
    "BACKOFF_MAX_SECONDS",
    "DEFAULT_MAX_ATTEMPTS",
    "DEFAULT_TOLERANCE_SECONDS",
    "DeliveryRequest",
    "DeliveryResponse",
    "EVENT_CATALOG",
    "EVENT_HEADER",
    "IDEMPOTENCY_HEADER",
    "LocalTransport",
    "SIGNATURE_HEADER",
    "WebhookTransport",
    "attempt_delivery",
    "backoff_seconds",
    "build_request",
    "create_endpoint",
    "dead_letters",
    "delivery_history",
    "due_deliveries",
    "emit_event",
    "generate_secret",
    "hash_secret",
    "list_endpoints",
    "replay_dead_letter",
    "rotate_secret",
    "sign_webhook",
    "subscribe",
    "verify_webhook_signature",
]
