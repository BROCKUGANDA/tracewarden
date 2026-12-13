"""Workspace access requests: public submit, token-guarded review/provision."""

from __future__ import annotations

import pytest

from tracewarden_api.services import email as email_service

BODY = {
    "organization_name": "Acme Security Operations",
    "contact_email": "soc@acme.example.com",
    "intended_use": "Verify our LangGraph agents' tool calls before production rollout.",
}


@pytest.fixture
def mail_outbox(monkeypatch: pytest.MonkeyPatch) -> dict[str, list]:
    captured: dict[str, list] = {"sent": [], "owner": []}

    def fake_send(kind, recipients, ctx, **_kwargs):
        captured["sent"].append((kind, list(recipients), dict(ctx)))

    def fake_owner(kind, ctx, **_kwargs):
        captured["owner"].append((kind, dict(ctx)))

    monkeypatch.setattr(email_service, "send_async", fake_send)
    monkeypatch.setattr(email_service, "owner_notify", fake_owner)
    return captured


@pytest.fixture
def provisioned_settings(app):
    app.state.settings.provision_token = "tok_test_123"
    app.state.settings.owner_notify_email = "owner@tracewarden.test"
    app.state.settings.resend_api_key = "re_test"  # marks sends as enabled
    app.state.settings.email_from = "TRACEWARDEN <noreply@tracewarden.test>"
    return app.state.settings


def test_submit_request_notifies_owner_and_confirms_requester(client, mail_outbox):
    res = client.post("/api/v1/access-requests", json=BODY)
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["status"] == "pending"
    assert data["contact_email"] == "soc@acme.example.com"

    kinds = [kind for kind, _rcpt, _ctx in mail_outbox["sent"]]
    assert "access_request_confirmation" in kinds
    assert any(
        kind == "access_request_received" for kind, _ctx in mail_outbox["owner"]
    )
    # The requester confirmation goes to the requester; the owner notify is
    # routed via owner_notify, not send_async.
    for kind, recipients, _ctx in mail_outbox["sent"]:
        if kind == "access_request_confirmation":
            assert recipients == ["soc@acme.example.com"]
        assert kind != "access_request_received"  # owner path only


def test_duplicate_pending_request_is_throttled(client, mail_outbox):
    assert client.post("/api/v1/access-requests", json=BODY).status_code == 201
    res = client.post("/api/v1/access-requests", json=BODY)
    assert res.status_code == 429
    assert res.json()["code"] == "request-throttled"


def test_validation_rejects_short_use_and_bad_email(client):
    assert client.post(
        "/api/v1/access-requests",
        json={**BODY, "intended_use": "short"},
    ).status_code == 422
    assert client.post(
        "/api/v1/access-requests",
        json={**BODY, "contact_email": "not-an-email"},
    ).status_code == 422


def test_list_requires_token(app, provisioned_settings, client):
    res = client.get("/api/v1/access-requests")
    assert res.status_code == 403
    res = client.get(
        "/api/v1/access-requests", headers={"X-Provision-Token": "wrong"}
    )
    assert res.status_code == 403


def test_provisioning_disabled_without_token(client):
    res = client.get(
        "/api/v1/access-requests", headers={"X-Provision-Token": "tok_test_123"}
    )
    assert res.status_code == 503
    assert res.json()["code"] == "provisioning-disabled"


def test_provision_creates_workspace_and_sends_welcome(
    app, provisioned_settings, client, mail_outbox
):
    created = client.post("/api/v1/access-requests", json=BODY).json()

    res = client.post(
        f"/api/v1/access-requests/{created['id']}/provision",
        headers={"X-Provision-Token": "tok_test_123"},
    )
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "no-store"
    data = res.json()
    assert data["request"]["status"] == "approved"
    assert data["request"]["provisioned_tenant_id"] == data["tenant_id"]
    assert data["credential_prefix"].startswith("twk_")
    assert data["bootstrap_api_key"].startswith("twk_")
    assert data["welcome_email_queued"] is True

    # Welcome email is a notification only; the bootstrap credential stays in
    # the token-protected provisioning response.
    welcome = [x for x in mail_outbox["sent"] if x[0] == "welcome_provisioned"]
    assert len(welcome) == 1
    _kind, recipients, ctx = welcome[0]
    assert recipients == ["soc@acme.example.com"]
    assert "api_key" not in ctx

    # The provisioned owner credential must actually work on scoped routes
    # (its internal "*" full-access marker), not just on unscoped /me.
    scoped = client.get(
        "/api/v1/traces",
        headers={"Authorization": f"Bearer {data['bootstrap_api_key']}"},
    )
    assert scoped.status_code == 200, scoped.text

    assert any(kind == "provisioned_notice" for kind, _ctx in mail_outbox["owner"])

    # Provisioning again conflicts.
    res = client.post(
        f"/api/v1/access-requests/{created['id']}/provision",
        headers={"X-Provision-Token": "tok_test_123"},
    )
    assert res.status_code == 409


def test_list_shows_pending_requests_with_token(
    app, provisioned_settings, client
):
    client.post("/api/v1/access-requests", json=BODY)
    res = client.get(
        "/api/v1/access-requests?status=pending",
        headers={"X-Provision-Token": "tok_test_123"},
    )
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) == 1
    assert rows[0]["organization_name"] == "Acme Security Operations"


def test_provision_unknown_request_404(app, provisioned_settings, client):
    res = client.post(
        "/api/v1/access-requests/00000000-0000-0000-0000-000000000000/provision",
        headers={"X-Provision-Token": "tok_test_123"},
    )
    assert res.status_code == 404


def test_welcome_template_never_renders_credential() -> None:
    subject, html, text = email_service.render(
        "welcome_provisioned",
        {
            "organization_name": "Acme",
            "plan_name": "Developer",
            "api_key": "twk__LIVEKEY123",
        },
    )
    assert "twk__LIVEKEY123" not in html
    assert "twk__LIVEKEY123" not in text
    assert "retrieve or rotate" in text.lower()


def test_owner_notification_templates_render() -> None:
    for kind in ("access_request_received", "provisioned_notice"):
        subject, html, text = email_service.render(
            kind,
            {
                "organization_name": "Acme",
                "contact_email": "soc@acme.example.com",
                "intended_use": "Agent verification for payments workflows.",
                "created_at": "08 Dec 2026",
                "plan_name": "Developer",
                "prefix": "twk__abcd",
                "tenant_id": "t-123",
            },
        )
        assert subject and html and text
    subject, _html, text = email_service.render(
        "credential_revoked",
        {
            "name": "ci-key",
            "prefix": "twk__abcd",
            "revoked_at": "08 Dec 2026",
            "organization_name": "Acme",
            "actor_email": "admin@acme.test",
        },
    )
    assert "ci-key" in subject and "revoked" in text.lower()
    subject, _html, _text = email_service.render(
        "subscription_canceled",
        {"organization_name": "Acme", "reason": "canceled at the payment provider", "ended_at": "08 Dec 2026"},
    )
    assert "canceled" in subject.lower()
