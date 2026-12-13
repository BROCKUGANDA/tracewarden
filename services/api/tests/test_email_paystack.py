"""Offline contract tests: Resend email sender and Paystack provider.

Both integrations are credential-gated by design: without keys they must
refuse/skip loudly, never fake a send or a payment. With keys, the wire
contracts (Resend payload, Paystack HMAC-SHA512 webhook) are verified here
with fakes — no network.
"""

from __future__ import annotations

import json

import pytest

from tracewarden_api.commercial.payments import (
    PaystackProvider,
    ProviderUnavailable,
    WebhookVerificationError,
)
from tracewarden_api.config import Settings
from tracewarden_api.services import email


def _settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "environment": "test",
        "email_from": "TRACEWARDEN <noreply@tracewarden.test>",
    }
    base.update(overrides)
    return Settings(**base)


# --------------------------------------------------------------------------- #
# Resend email
# --------------------------------------------------------------------------- #


class _SyncThread:
    """Runs the target inline so fire-and-forget sends are assertable."""

    def __init__(self, target=None, **_kwargs) -> None:
        self._target = target

    def start(self) -> None:
        if self._target is not None:
            self._target()


class _FakeResponse:
    status_code = 200
    text = "ok"


class _FakeClient:
    captured: dict = {}

    def __init__(self, **_kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None

    def post(self, url, json=None, headers=None) -> _FakeResponse:
        _FakeClient.captured = {"url": url, "json": json, "headers": headers}
        return _FakeResponse()


def test_render_known_kind_and_unknown_raises():
    subject, html_body, text_body = email.render("invoice_paid", {"invoice_number": "INV-1"})
    assert "INV-1" in subject and "INV-1" in html_body and "INV-1" in text_body
    with pytest.raises(ValueError, match="unknown email kind"):
        email.render("nope", {})


def test_send_skipped_without_resend_key(monkeypatch):
    monkeypatch.setattr(email, "get_settings", lambda: _settings(resend_api_key=""))
    started = []
    monkeypatch.setattr(email.threading, "Thread", lambda **kw: started.append(kw))
    email.send_async("invoice_paid", ["owner@test"], {"invoice_number": "INV-1"})
    assert started == []  # no thread, no send attempt


def test_send_posts_to_resend_with_override_recipient(monkeypatch):
    monkeypatch.setattr(
        email,
        "get_settings",
        lambda: _settings(
            resend_api_key="re_test_key",
            email_override_recipient="override@test",
        ),
    )
    monkeypatch.setattr(email.threading, "Thread", _SyncThread)
    monkeypatch.setattr(email.httpx, "Client", _FakeClient)
    email.send_async("invoice_paid", ["owner@test"], {"invoice_number": "INV-9"})
    captured = _FakeClient.captured
    assert captured["url"] == email.RESEND_API_URL
    assert captured["headers"]["Authorization"] == "Bearer re_test_key"
    assert captured["json"]["to"] == ["override@test"]  # staging override wins
    assert "INV-9" in captured["json"]["subject"]


# --------------------------------------------------------------------------- #
# Paystack
# --------------------------------------------------------------------------- #


def test_paystack_refuses_rest_without_secret_key():
    provider = PaystackProvider(secret_key=None, webhook_secret=None)
    provider._secret_key = None  # env fallback must not leak a real key in tests
    with pytest.raises(ProviderUnavailable):
        provider.create_checkout(
            tenant_id="t1",
            plan_slug="team",
            billing_interval="monthly",
            amount=100,
            currency="USD",
            success_url="https://x.test/ok",
            cancel_url="https://x.test/no",
        )


def test_paystack_webhook_roundtrip_and_tamper_rejected():
    provider = PaystackProvider(secret_key="sk_test_SECRET")
    payload = json.dumps(
        {"event": "charge.success", "data": {"reference": "tw_ref_1", "amount": 500}}
    ).encode()
    signature = provider.sign_webhook(payload)
    verification = provider.verify_webhook(payload, signature)
    assert verification.event_type == "charge.success"
    assert verification.event_id == "tw_ref_1"
    with pytest.raises(WebhookVerificationError):
        provider.verify_webhook(payload + b" ", signature)  # tampered body
    with pytest.raises(WebhookVerificationError):
        provider.verify_webhook(payload, "deadbeef")  # forged signature


def test_paystack_webhook_requires_some_key():
    provider = PaystackProvider(secret_key=None, webhook_secret=None)
    provider._secret_key = None
    provider._webhook_secret = None
    with pytest.raises(ProviderUnavailable):
        provider.verify_webhook(b"{}", "anything")
