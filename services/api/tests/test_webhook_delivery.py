"""Webhook subscriptions, signed delivery, retries, idempotency and dead-letter."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from tracewarden_api.commercial import webhooks
from tracewarden_api.commercial.webhook_secrets import WebhookSecretCipher
from tracewarden_api.commercial.webhooks import LocalTransport
from tracewarden_api.models import WebhookDelivery, WebhookEndpoint, WebhookEvent
from tracewarden_api.webhook_worker import process_due_deliveries

from .conftest import auth

NOW = datetime(2026, 3, 15, 12, 0, tzinfo=UTC)
TEST_WEBHOOK_ENCRYPTION_KEY = "test-webhook-secret-encryption-key-32-bytes"


def _endpoint(session, tenant_id: str, events: list[str] | None = None):
    endpoint, secret = webhooks.create_endpoint(
        session,
        tenant_id=tenant_id,
        url="https://hooks.example.test/tracewarden",
        events=events or ["analysis.completed"],
        secret_cipher=WebhookSecretCipher(TEST_WEBHOOK_ENCRYPTION_KEY),
    )
    session.commit()
    return endpoint, secret


def test_event_catalog_lists_required_events():
    required = {
        "analysis.completed",
        "finding.high_severity",
        "incident.critical",
        "verification.failed",
        "miner.unavailable",
        "network.degraded",
        "policy.violation",
    }
    assert required <= set(webhooks.EVENT_CATALOG)


def test_endpoint_create_returns_secret_once_and_hashes_it(client, app, tenants):
    tenant = tenants["alpha"]
    resp = client.post(
        "/api/v1/billing/webhook-endpoints",
        json={"url": "https://hooks.example.test/a", "events": ["analysis.completed"]},
        headers=auth(tenant),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["secret"].startswith("whsec_")
    assert body["secret_prefix"] == body["secret"][:12]

    with app.state.session_factory() as session:
        endpoint = session.get(WebhookEndpoint, body["id"])
        assert endpoint is not None
        assert endpoint.secret_hash == webhooks.hash_secret(body["secret"])
        assert endpoint.secret_ciphertext is not None
        assert body["secret"] not in endpoint.secret_ciphertext
        cipher = WebhookSecretCipher(app.state.settings.webhook_secret_encryption_key)
        assert cipher.decrypt(
            endpoint.secret_ciphertext,
            tenant_id=tenant.org.id,
            endpoint_id=endpoint.id,
        ) == body["secret"]

    listing = client.get("/api/v1/billing/webhook-endpoints", headers=auth(tenant)).json()
    assert all("secret" not in item for item in listing)


def test_signed_endpoint_rejects_unsafe_destinations(client, tenants):
    headers = auth(tenants["alpha"])
    unsafe_urls = (
        "http://hooks.example.test/a",
        "https://127.0.0.1/a",
        "https://[::1]/a",
        "https://localhost/a",
        "https://hooks.local/a",
        "https://hooks.internal/a",
        "https://user:secret@hooks.example.test/a",
        "https://hooks.example.test/a#fragment",
    )
    for url in unsafe_urls:
        response = client.post(
            "/api/v1/billing/webhook-endpoints",
            json={"url": url, "events": ["analysis.completed"]},
            headers=headers,
        )
        assert response.status_code == 422, (url, response.text)

    created = client.post(
        "/api/v1/billing/webhook-endpoints",
        json={"url": "https://hooks.example.test/a", "events": ["analysis.completed"]},
        headers=headers,
    )
    endpoint_id = created.json()["id"]
    updated = client.patch(
        f"/api/v1/billing/webhook-endpoints/{endpoint_id}",
        json={"url": "http://127.0.0.1/internal"},
        headers=headers,
    )
    assert updated.status_code == 422, updated.text


def test_unknown_event_is_rejected(client, tenants):
    resp = client.post(
        "/api/v1/billing/webhook-endpoints",
        json={"url": "https://hooks.example.test/a", "events": ["bogus.event"]},
        headers=auth(tenants["alpha"]),
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "unknown-event"


def test_secret_rotation_and_subscription_management(client, tenants):
    tenant = tenants["alpha"]
    created = client.post(
        "/api/v1/billing/webhook-endpoints",
        json={"url": "https://hooks.example.test/a", "events": ["analysis.completed"]},
        headers=auth(tenant),
    ).json()
    rotated = client.post(
        f"/api/v1/billing/webhook-endpoints/{created['id']}/rotate-secret", headers=auth(tenant)
    ).json()
    assert rotated["secret"] != created["secret"]
    updated = client.patch(
        f"/api/v1/billing/webhook-endpoints/{created['id']}",
        json={"events": ["analysis.completed", "policy.violation"], "is_active": False},
        headers=auth(tenant),
    ).json()
    assert sorted(updated["events"]) == ["analysis.completed", "policy.violation"]
    assert updated["is_active"] is False


def test_signature_verifies_and_rejects_tampering(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        endpoint, secret = _endpoint(session, tenant_id)
        event, deliveries, created = webhooks.emit_event(
            session,
            tenant_id=tenant_id,
            event_type="analysis.completed",
            event_key="evt-1",
            payload={"task_id": "t1"},
            now=NOW,
        )
        assert created and len(deliveries) == 1
        request = webhooks.build_request(
            deliveries[0], endpoint, event, secret, now=int(NOW.timestamp())
        )
        header = request.headers[webhooks.SIGNATURE_HEADER]
        assert webhooks.verify_webhook_signature(
            secret, header, request.body, now=int(NOW.timestamp())
        )
        # Tampered body fails.
        assert not webhooks.verify_webhook_signature(
            secret, header, request.body + b"x", now=int(NOW.timestamp())
        )
        # Wrong secret fails.
        assert not webhooks.verify_webhook_signature(
            "wrong", header, request.body, now=int(NOW.timestamp())
        )
        # Replay outside tolerance fails.
        assert not webhooks.verify_webhook_signature(
            secret, header, request.body, now=int(NOW.timestamp()) + 3600
        )
        assert json.loads(request.body)["data"] == {"task_id": "t1"}


def test_emit_is_idempotent_per_event_key(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        _endpoint(session, tenant_id)
        _, first, created_a = webhooks.emit_event(
            session,
            tenant_id=tenant_id,
            event_type="analysis.completed",
            event_key="dup",
            now=NOW,
        )
        _, second, created_b = webhooks.emit_event(
            session,
            tenant_id=tenant_id,
            event_type="analysis.completed",
            event_key="dup",
            now=NOW,
        )
        session.commit()
        assert created_a is True
        assert created_b is False
        assert len(first) == 1
        assert second == []
        assert session.query(WebhookEvent).count() == 1
        assert session.query(WebhookDelivery).count() == 1


def _run_delivery_app(app, tenant_id, responses, *, max_attempts=None):
    """Drive attempts through the scripted transport, returning the delivery."""
    factory = app.state.session_factory
    transport = webhooks.LocalTransport(responses)
    secret = "whsec_test"
    with factory() as session:
        endpoint = session.scalar(select(WebhookEndpoint).where(WebhookEndpoint.tenant_id == tenant_id))
        event, deliveries, _ = webhooks.emit_event(
            session,
            tenant_id=tenant_id,
            event_type="analysis.completed",
            event_key="deliver-1",
            payload={"n": 1},
            now=NOW,
        )
        delivery = deliveries[0]
        if max_attempts is not None:
            delivery.max_attempts = max_attempts
        session.commit()
        moment = NOW
        while delivery.status in ("pending", "retrying"):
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
            moment = moment + timedelta(seconds=webhooks.backoff_seconds(delivery.attempt_count))
        return delivery.id, transport


def test_worker_decrypts_secret_leases_due_work_and_records_delivery(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        endpoint, secret = _endpoint(session, tenant_id)
        event, deliveries, created = webhooks.emit_event(
            session,
            tenant_id=tenant_id,
            event_type="analysis.completed",
            event_key="worker-event-1",
            payload={"analysis_task_id": "task-1"},
            now=NOW,
        )
        assert created and len(deliveries) == 1
        delivery_id = deliveries[0].id
        session.commit()

    transport = LocalTransport({endpoint.url: [202]})
    cipher = WebhookSecretCipher(TEST_WEBHOOK_ENCRYPTION_KEY)
    processed = process_due_deliveries(
        app.state.session_factory,
        transport=transport,
        secret_cipher=cipher,
        now=NOW,
        lease_seconds=60,
    )

    assert processed == 1
    assert len(transport.requests) == 1
    request = transport.requests[0]
    assert webhooks.verify_webhook_signature(
        secret,
        request.headers[webhooks.SIGNATURE_HEADER],
        request.body,
        now=int(NOW.timestamp()),
    )
    with app.state.session_factory() as session:
        delivery = session.get(WebhookDelivery, delivery_id)
        assert delivery is not None
        assert delivery.status == "delivered"
        assert delivery.lease_until is None
        assert delivery.attempt_count == 1

    assert process_due_deliveries(
        app.state.session_factory,
        transport=transport,
        secret_cipher=cipher,
        now=NOW + timedelta(minutes=1),
    ) == 0


def test_worker_dead_letters_endpoint_without_persisted_secret(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        endpoint, _secret = _endpoint(session, tenant_id)
        endpoint.secret_ciphertext = None
        _, deliveries, _ = webhooks.emit_event(
            session,
            tenant_id=tenant_id,
            event_type="analysis.completed",
            event_key="worker-missing-secret",
            now=NOW,
        )
        delivery_id = deliveries[0].id
        session.commit()

    transport = LocalTransport()
    processed = process_due_deliveries(
        app.state.session_factory,
        transport=transport,
        secret_cipher=WebhookSecretCipher(TEST_WEBHOOK_ENCRYPTION_KEY),
        now=NOW,
    )
    assert processed == 1
    assert transport.requests == []
    with app.state.session_factory() as session:
        delivery = session.get(WebhookDelivery, delivery_id)
        assert delivery is not None
        assert delivery.status == "dead_lettered"
        assert "rotate" in delivery.last_error


def test_claimed_delivery_is_hidden_until_lease_expires(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        _endpoint(session, tenant_id)
        _, deliveries, _ = webhooks.emit_event(
            session,
            tenant_id=tenant_id,
            event_type="analysis.completed",
            event_key="worker-lease-test",
            now=NOW,
        )
        delivery_id = deliveries[0].id
        first_claim = webhooks.claim_due_deliveries(session, now=NOW, lease_seconds=60)
        assert [row.id for row in first_claim] == [delivery_id]
        session.commit()

    with app.state.session_factory() as session:
        assert webhooks.renew_delivery_lease(
            session,
            delivery_id,
            claimed_lease_until=NOW + timedelta(seconds=60),
            now=NOW + timedelta(seconds=60),
            lease_seconds=60,
        ) is None
        assert webhooks.claim_due_deliveries(
            session, now=NOW + timedelta(seconds=59), lease_seconds=60
        ) == []
        session.commit()

    with app.state.session_factory() as session:
        reclaimed = webhooks.claim_due_deliveries(
            session, now=NOW + timedelta(seconds=61), lease_seconds=60
        )
        assert [row.id for row in reclaimed] == [delivery_id]
        session.commit()


def test_delivery_succeeds_first_time(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        _endpoint(session, tenant_id)
    delivery_id, transport = _run_delivery_app(
        app, tenant_id, {"https://hooks.example.test/tracewarden": [200]}
    )
    with app.state.session_factory() as session:
        delivery = session.get(WebhookDelivery, delivery_id)
        assert delivery.status == "delivered"
        assert delivery.attempt_count == 1
        assert delivery.delivered_at is not None
    assert len(transport.requests) == 1
    # The signed request carried the idempotency key and event id headers.
    headers = transport.requests[0].headers
    assert headers[webhooks.IDEMPOTENCY_HEADER]
    assert headers[webhooks.EVENT_HEADER]


def test_retries_then_dead_letter(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        _endpoint(session, tenant_id)
    delivery_id, transport = _run_delivery_app(
        app,
        tenant_id,
        {"https://hooks.example.test/tracewarden": [500]},
        max_attempts=3,
    )
    with app.state.session_factory() as session:
        delivery = session.get(WebhookDelivery, delivery_id)
        assert delivery.status == "dead_lettered"
        assert delivery.attempt_count == 3
        assert delivery.dead_lettered_at is not None
        attempts = delivery.id
        assert session.query(WebhookDelivery).filter_by(id=attempts).one().last_status_code == 500
    assert len(transport.requests) == 3


def test_client_error_dead_letters_without_retry(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        _endpoint(session, tenant_id)
    delivery_id, transport = _run_delivery_app(
        app,
        tenant_id,
        {"https://hooks.example.test/tracewarden": [400, 200]},
    )
    with app.state.session_factory() as session:
        delivery = session.get(WebhookDelivery, delivery_id)
        assert delivery is not None
        assert delivery.status == "dead_lettered"
        assert delivery.attempt_count == 1
    assert len(transport.requests) == 1


def test_retry_then_success(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        _endpoint(session, tenant_id)
    delivery_id, transport = _run_delivery_app(
        app,
        tenant_id,
        {"https://hooks.example.test/tracewarden": [500, 503, 200]},
        max_attempts=5,
    )
    with app.state.session_factory() as session:
        delivery = session.get(WebhookDelivery, delivery_id)
        assert delivery.status == "delivered"
        assert delivery.attempt_count == 3
        # Attempts are recorded individually in history.
        from tracewarden_api.models import WebhookDeliveryAttempt

        history = session.scalars(
            select(WebhookDeliveryAttempt)
            .where(WebhookDeliveryAttempt.delivery_id == delivery_id)
            .order_by(WebhookDeliveryAttempt.attempt_number)
        ).all()
        assert [h.status_code for h in history] == [500, 503, 200]
        assert [h.success for h in history] == [False, False, True]
    assert len(transport.requests) == 3


def test_backoff_is_exponential_and_capped():
    assert webhooks.backoff_seconds(1) == 30
    assert webhooks.backoff_seconds(2) == 60
    assert webhooks.backoff_seconds(3) == 120
    assert webhooks.backoff_seconds(20) == webhooks.BACKOFF_MAX_SECONDS


def test_dead_letter_replay_via_api(client, app, tenants):
    tenant = tenants["alpha"]
    tenant_id = tenant.org.id
    with app.state.session_factory() as session:
        _endpoint(session, tenant_id)
    delivery_id, _ = _run_delivery_app(
        app, tenant_id, {"https://hooks.example.test/tracewarden": [500]}, max_attempts=1
    )
    listing = client.get(
        "/api/v1/billing/webhook-deliveries", params={"dead_letter": True}, headers=auth(tenant)
    ).json()
    assert any(item["id"] == delivery_id for item in listing)
    replay = client.post(
        f"/api/v1/billing/webhook-deliveries/{delivery_id}/replay", headers=auth(tenant)
    )
    assert replay.status_code == 200
    assert replay.json()["status"] == "pending"
    assert replay.json()["attempt_count"] == 0


def test_only_subscribed_endpoints_receive_events(app, tenants):
    tenant_id = tenants["alpha"].org.id
    with app.state.session_factory() as session:
        _endpoint(session, tenant_id, ["analysis.completed"])
        _, deliveries, created = webhooks.emit_event(
            session,
            tenant_id=tenant_id,
            event_type="policy.violation",
            event_key="pv-1",
            now=NOW,
        )
        session.commit()
        assert created is True
        assert deliveries == []
