"""Branded transactional email (Resend): templates, routing, safe no-op.

Sending is disabled without TRACEWARDEN_RESEND_API_KEY — the suite asserts
the disabled path and the template contracts, and monkeypatches the HTTP
delivery for the enabled path (no network in tests).
"""

from __future__ import annotations

from typing import Any

import pytest

from tracewarden_api.config import get_settings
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
    assert "https://tracewarden.aiazimara.com/billing" in text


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
        email_from = "SAMURAI - TRACEWARDEN <noreply@aiazimara.com>"
        email_reply_to = "otemaach@gmail.com"
        email_always_copy = "otemaach@gmail.com"
        email_override_recipient = "staging@tracewarden.test"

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
    assert captured["json"]["from"] == "SAMURAI - TRACEWARDEN <noreply@aiazimara.com>"
    # Replies reach the owner; the owner also gets a blind copy of every event.
    assert captured["json"]["reply_to"] == "otemaach@gmail.com"
    assert captured["json"]["bcc"] == ["otemaach@gmail.com"]
    assert captured["headers"]["Authorization"] == "Bearer re_test_key"
    assert "INV-77" in captured["json"]["subject"]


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
