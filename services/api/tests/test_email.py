"""Branded transactional email (Resend): templates, routing, safe no-op.

Sending is disabled without TRACEWARDEN_RESEND_API_KEY — the suite asserts
the disabled path and the template contracts, and monkeypatches the HTTP
delivery for the enabled path (no network in tests).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select

from tracewarden_api.config import Settings, get_settings
from tracewarden_api.models import EmailOutbox
from tracewarden_api.services import email as email_service


def test_invoice_paid_template_contains_invoice_and_status() -> None:
    subject, html_body, text = email_service.render(
        "invoice_paid",
        {
            "invoice_number": "INV-2026-0042",
            "total": 2900,
            "currency": "USD",
            "organization_name": "Acme Security",
            "plan_name": "Team",
            "period_end": "07 Jan 2027",
        },
    )
    assert "INV-2026-0042" in subject
    assert "PAID" in html_body
    assert "29.00 USD" in html_body
    assert "Acme Security" in html_body
    assert "INV-2026-0042" in text
    # Plain-text alternative carries the same facts without markup.
    assert "http://localhost:3000/billing" in text


def test_payment_failed_template_asks_for_action() -> None:
    subject, html_body, text = email_service.render(
        "payment_failed",
        {
            "invoice_number": "INV-2026-0042",
            "total": 2900,
            "currency": "USD",
            "organization_name": "Acme Security",
            "plan_name": "Team",
            "attempt_count": 2,
            "max_attempts": 4,
        },
    )
    assert "Payment failed" in subject
    assert "FAILED" in html_body
    assert "attempt 2 of 4" in html_body
    assert "Pay now" in text or "billing" in text


def test_credential_template_never_contains_the_secret() -> None:
    ctx: dict[str, Any] = {
        "name": "ci-key",
        "prefix": "twk__cXVb",
        "scopes": ["traces:read", "findings:write"],
        "expires_at": "never",
        "organization_name": "Acme Security",
        "actor_email": "owner@acme.test",
    }
    _subject, html_body, text = email_service.render("credential_created", ctx)
    # The full secret must never be rendered — only the prefix.
    assert "twk__cXVb" in html_body
    assert "traces:read" in html_body
    assert "revoke" in text.lower()


def test_provisioned_template_never_contains_the_api_key() -> None:
    api_key = "twk_live_sensitive_value"
    _subject, html_body, text = email_service.render(
        "welcome_provisioned",
        {
            "organization_name": "Acme Security",
            "plan_name": "Team",
            "api_key": api_key,
        },
    )
    assert api_key not in html_body
    assert api_key not in text


def test_unknown_kind_raises() -> None:
    with pytest.raises(ValueError):
        email_service.render("bogus_kind", {})

def test_send_async_is_a_safe_noop_without_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)
    # Ensure no delivery thread is spawned when the key is missing.
    called = {"http": False}

    class _FailingClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            called["http"] = True

        def __enter__(self) -> "_FailingClient":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def post(self, *args: Any, **kwargs: Any) -> Any:
            called["http"] = True
            raise AssertionError("must not reach Resend without an API key")

    monkeypatch.setattr(email_service.httpx, "Client", _FailingClient)
    email_service.send_async("invoice_paid", ["owner@acme.test"], {"invoice_number": "INV-1"})
    assert called["http"] is False


def test_send_async_delivers_via_resend_with_override_routing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import tracewarden_api.config as config_module

    class _OverrideSettings:
        resend_api_key = "re_test_key"
        email_from = "TRACEWARDEN <noreply@tracewarden.test>"
        email_reply_to = "support@tracewarden.test"
        email_always_copy = "owner@tracewarden.test"
        email_override_recipient = "staging@tracewarden.test"
        public_app_url = "https://tracewarden.test"

    monkeypatch.setattr(email_service, "get_settings", lambda: _OverrideSettings())
    # The email module also calls get_settings at import-adjacent sites via
    # config.get_settings; patch that reference too for determinism.
    monkeypatch.setattr(config_module, "get_settings", lambda: _OverrideSettings())

    captured: dict[str, Any] = {}

    class _FakeResponse:
        status_code = 202
        text = "queued"

    class _FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_FakeClient":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def post(self, url: str, json: dict, headers: dict) -> _FakeResponse:
            captured["url"] = url
            captured["json"] = json
            captured["headers"] = headers
            return _FakeResponse()

    monkeypatch.setattr(email_service.httpx, "Client", _FakeClient)

    email_service.send_async(
        "invoice_paid",
        ["owner@acme.test", "admin@acme.test"],
        {"invoice_number": "INV-77", "total": 5000, "currency": "USD"},
    )
    # Wait for the daemon thread deterministically: send_async returns before
    # delivery; poll briefly for the capture.
    import time

    deadline = time.monotonic() + 5
    while "url" not in captured and time.monotonic() < deadline:
        time.sleep(0.01)
    assert captured["url"] == email_service.RESEND_API_URL
    assert captured["json"]["to"] == ["staging@tracewarden.test"]
    assert captured["json"]["from"] == "TRACEWARDEN <noreply@tracewarden.test>"
    # Replies can reach the owner, but customer messages are never blind-copied.
    assert captured["json"]["reply_to"] == "support@tracewarden.test"
    assert "bcc" not in captured["json"]
    assert captured["headers"]["Authorization"] == "Bearer re_test_key"
    assert "INV-77" in captured["json"]["subject"]


def test_email_addresses_are_not_hardcoded(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "TRACEWARDEN_EMAIL_FROM",
        "TRACEWARDEN_EMAIL_REPLY_TO",
        "TRACEWARDEN_EMAIL_ALWAYS_COPY",
        "TRACEWARDEN_OWNER_NOTIFY_EMAIL",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)
    assert settings.email_from == ""
    assert settings.email_reply_to == ""
    assert settings.owner_notify_email == ""


def test_resend_requires_a_configured_sender() -> None:
    with pytest.raises(ValueError, match="TRACEWARDEN_EMAIL_FROM is required"):
        Settings(_env_file=None, resend_api_key="re_test_key")


def test_email_outbox_deduplicates_and_sends_with_provider_idempotency(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(
        _env_file=None,
        resend_api_key="re_test_key",
        email_from="TRACEWARDEN <notifications@tracewarden.test>",
    )
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)
    delivered: list[dict[str, Any]] = []

    class _Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, str]:
            return {"id": "re_email_test"}

    class _Client:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_Client":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def post(self, url: str, *, json: dict[str, Any], headers: dict[str, str]) -> _Response:
            delivered.append({"url": url, "json": json, "headers": headers})
            return _Response()

    monkeypatch.setattr(email_service.httpx, "Client", _Client)
    context = {"organization_name": "Acme", "api_key": "twk_do_not_persist"}
    with app.state.session_factory() as session:
        email_service.send_async(
            "welcome_provisioned",
            ["owner@acme.test"],
            context,
            db=session,
            idempotency_key="welcome:request-1:owner",
        )
        email_service.send_async(
            "welcome_provisioned",
            ["owner@acme.test"],
            context,
            db=session,
            idempotency_key="welcome:request-1:owner",
        )
        session.commit()
        queued = session.scalars(select(EmailOutbox)).all()
        assert len(queued) == 1
        assert "twk_do_not_persist" not in queued[0].html_body
        assert "twk_do_not_persist" not in queued[0].text_body

    assert email_service.process_email_outbox_batch(app.state.session_factory, settings) == 1
    assert len(delivered) == 1
    assert delivered[0]["headers"]["Idempotency-Key"].startswith("tracewarden-")
    with app.state.session_factory() as session:
        row = session.scalar(select(EmailOutbox))
        assert row is not None
        assert row.status == "delivered"
        assert row.attempt_count == 1
        assert row.sent_at is not None


def test_email_outbox_marks_permanent_provider_failure(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(
        _env_file=None,
        resend_api_key="re_test_key",
        email_from="TRACEWARDEN <notifications@tracewarden.test>",
        email_outbox_max_attempts=1,
    )
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)

    class _Client:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_Client":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def post(self, url: str, *, json: dict[str, Any], headers: dict[str, str]):
            request = email_service.httpx.Request("POST", url)
            response = email_service.httpx.Response(400, request=request)
            response.raise_for_status()

    monkeypatch.setattr(email_service.httpx, "Client", _Client)
    with app.state.session_factory() as session:
        email_service.send_async(
            "access_request_confirmation",
            ["user@acme.test"],
            {},
            db=session,
            idempotency_key="access-request:1:confirmation",
        )
        session.commit()

    assert email_service.process_email_outbox_batch(app.state.session_factory, settings) == 1
    with app.state.session_factory() as session:
        row = session.scalar(select(EmailOutbox))
        assert row is not None
        assert row.status == "dead_lettered"
        assert row.attempt_count == 1
        assert row.last_error == "Resend HTTP 400"


def test_billing_recipients_returns_owner_and_admin_emails() -> None:
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session as DbSession

    from tracewarden_api.main import bootstrap_roles
    from tracewarden_api.models import (
        ApiCredential,
        Base,
        Membership,
        Organization,
        Role,
        User,
    )
    from tracewarden_api.services.email import billing_recipients

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    bootstrap_roles(lambda: DbSession(engine))
    with DbSession(engine) as session:
        org = Organization(name="Acme", slug="acme")
        owner = User(email="o@acme.test")
        admin = User(email="a@acme.test")
        analyst = User(email="x@acme.test")
        session.add_all([org, owner, admin, analyst])
        session.flush()
        owner_role = session.scalar(select(Role).where(Role.slug == "owner"))
        admin_role = session.scalar(select(Role).where(Role.slug == "admin"))
        analyst_role = session.scalar(select(Role).where(Role.slug == "analyst"))
        session.add_all(
            [
                Membership(tenant_id=org.id, user_id=owner.id, role_id=owner_role.id),
                Membership(tenant_id=org.id, user_id=admin.id, role_id=admin_role.id),
                Membership(tenant_id=org.id, user_id=analyst.id, role_id=analyst_role.id),
            ]
        )
        session.add(
            ApiCredential(
                tenant_id=org.id,
                user_id=owner.id,
                name="k",
                prefix="twk__aaaa",
                hashed_key="x",
            )
        )
        session.commit()

        emails = billing_recipients(session, org.id)
        assert sorted(emails) == ["a@acme.test", "o@acme.test"]
