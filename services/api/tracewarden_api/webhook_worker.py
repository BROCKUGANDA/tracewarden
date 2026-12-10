"""Durable webhook delivery worker, run separately from API replicas.

Use ``python -m tracewarden_api.webhook_worker`` with
``TRACEWARDEN_WEBHOOK_DELIVERY_MODE=http`` for network delivery. The ``local``
mode is deterministic and never opens a socket; it is intended for local demos
and tests only.
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import UTC, datetime

from sqlalchemy.orm import sessionmaker

from tracewarden_api.commercial import webhooks
from tracewarden_api.commercial.webhook_secrets import WebhookSecretCipher
from tracewarden_api.commercial.webhook_transport import HTTPWebhookTransport
from tracewarden_api.commercial.webhooks import (
    LocalTransport,
    WebhookTransport,
)
from tracewarden_api.config import Settings, get_settings
from tracewarden_api.db import create_db_engine, create_session_factory
from tracewarden_api.models import (
    WebhookDelivery,
    WebhookDeliveryAttempt,
    WebhookEndpoint,
    WebhookEvent,
)

logger = logging.getLogger("tracewarden.webhook_worker")
SessionFactory = sessionmaker


def _same_instant(left: datetime | None, right: datetime | None) -> bool:
    if left is None or right is None:
        return left is right
    if left.tzinfo is not None:
        left = left.astimezone(UTC).replace(tzinfo=None)
    if right.tzinfo is not None:
        right = right.astimezone(UTC).replace(tzinfo=None)
    return left == right


def _record_preflight_failure(
    session,
    delivery: WebhookDelivery,
    *,
    reason: str,
    now: datetime,
) -> None:
    delivery.attempt_count += 1
    delivery.status = "dead_lettered"
    delivery.last_attempt_at = now
    delivery.last_status_code = None
    delivery.last_error = reason[:500]
    delivery.dead_lettered_at = now
    delivery.next_attempt_at = None
    delivery.lease_until = None
    session.add(
        WebhookDeliveryAttempt(
            tenant_id=delivery.tenant_id,
            delivery_id=delivery.id,
            attempt_number=delivery.attempt_count,
            status_code=None,
            success=False,
            error=reason[:500],
            duration_ms=0,
            request_signature=None,
        )
    )


def process_due_deliveries(
    session_factory: SessionFactory,
    *,
    transport: WebhookTransport,
    secret_cipher: WebhookSecretCipher,
    now: datetime | None = None,
    limit: int = 100,
    lease_seconds: int = 60,
) -> int:
    """Lease and process one durable batch. Returns attempts recorded."""
    claim_time = now or datetime.now(UTC)
    with session_factory() as session:
        claimed = webhooks.claim_due_deliveries(
            session,
            now=claim_time,
            limit=limit,
            lease_seconds=lease_seconds,
        )
        leases = [(delivery.id, delivery.lease_until) for delivery in claimed]
        session.commit()

    processed = 0
    for delivery_id, claimed_lease_until in leases:
        with session_factory() as session:
            delivery = session.get(WebhookDelivery, delivery_id)
            if (
                delivery is None
                or delivery.status != "processing"
                or not _same_instant(delivery.lease_until, claimed_lease_until)
            ):
                continue

            moment = now or datetime.now(UTC)
            renewed_lease_until = webhooks.renew_delivery_lease(
                session,
                delivery.id,
                claimed_lease_until=claimed_lease_until,
                now=moment,
                lease_seconds=lease_seconds,
            )
            if renewed_lease_until is None:
                continue
            delivery.lease_until = renewed_lease_until
            # Release database locks before inspecting the endpoint and doing
            # outbound work. The lease covers the bounded HTTP timeout.
            session.commit()

            endpoint = session.get(WebhookEndpoint, delivery.endpoint_id)
            event = session.get(WebhookEvent, delivery.event_id)
            failure: str | None = None
            secret: str | None = None
            if endpoint is None or not endpoint.is_active:
                failure = "endpoint is unavailable or inactive"
            elif event is None:
                failure = "webhook event record is unavailable"
            elif not endpoint.secret_ciphertext:
                failure = "signing secret unavailable; rotate the endpoint secret"
            else:
                try:
                    secret = secret_cipher.decrypt(
                        endpoint.secret_ciphertext,
                        tenant_id=endpoint.tenant_id,
                        endpoint_id=endpoint.id,
                    )
                except ValueError:
                    failure = "signing secret could not be decrypted; check key configuration"

            if failure is not None:
                _record_preflight_failure(session, delivery, reason=failure, now=moment)
            else:
                assert endpoint is not None and event is not None and secret is not None
                webhooks.attempt_delivery(
                    session,
                    delivery=delivery,
                    endpoint=endpoint,
                    event=event,
                    secret=secret,
                    transport=transport,
                    now=moment,
                )
            session.commit()
            processed += 1
    return processed


def _transport_for(settings: Settings) -> WebhookTransport:
    if settings.webhook_delivery_mode == "http":
        return HTTPWebhookTransport()
    if settings.webhook_delivery_mode == "local":
        if settings.environment.casefold() == "production":
            raise RuntimeError("Local webhook delivery mode is not allowed in production.")
        return LocalTransport()
    raise RuntimeError(
        "Webhook worker is disabled; set TRACEWARDEN_WEBHOOK_DELIVERY_MODE to http or local."
    )


def run_worker(*, settings: Settings | None = None, once: bool = False) -> int:
    settings = settings or get_settings()
    transport = _transport_for(settings)
    cipher = WebhookSecretCipher(settings.webhook_secret_encryption_key)
    engine = create_db_engine(settings)
    session_factory = create_session_factory(engine)
    total = 0
    try:
        while True:
            count = process_due_deliveries(
                session_factory,
                transport=transport,
                secret_cipher=cipher,
                limit=settings.webhook_delivery_batch_size,
                lease_seconds=settings.webhook_delivery_lease_seconds,
            )
            total += count
            if once:
                return total
            if count == 0:
                time.sleep(settings.webhook_delivery_poll_seconds)
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="TRACEWARDEN webhook delivery worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="process one due batch, then exit",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        processed = run_worker(once=args.once)
    except Exception as exc:
        logger.error("webhook worker stopped: %s", type(exc).__name__)
        return 1
    logger.info("webhook worker stopped after %d delivery attempts", processed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
