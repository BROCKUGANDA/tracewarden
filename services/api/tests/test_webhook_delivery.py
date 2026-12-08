"""Webhook subscriptions, signed delivery, retries, idempotency and dead-letter."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from tracewarden_api.commercial import webhooks
from tracewarden_api.models import WebhookDelivery, WebhookEndpoint, WebhookEvent

from .conftest import auth

NOW = datetime(2026, 3, 15, 12, 0, tzinfo=UTC)


def _endpoint(session, tenant_id: str, events: list[str] | None = None):
    endpoint, secret = webhooks.create_endpoint(
        session,
        tenant_id=tenant_id,
        url="https://hooks.example.test/tracewarden",
        events=events or ["analysis.completed"],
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


def test_endpoint_create_returns_secret_once_and_hashes_it(client, tenants):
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

    listing = client.get("/api/v1/billing/webhook-endpoints", headers=auth(tenant)).json()
    assert all("secret" not in item for item in listing)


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
