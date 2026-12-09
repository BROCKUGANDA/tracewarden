"""Payment provider adapter, invoice issuance and provider webhook handling."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import base64
import json

import pytest
from sqlalchemy import select

from tracewarden_api.commercial import billing, subscriptions
from tracewarden_api.commercial.payments import (
    DodoPaymentsProvider,
    LocalPaymentProvider,
    PaymentProcessorError,
    PaymentProvider,
    PaystackProvider,
    ProviderUnavailable,
    WebhookVerificationError,
    sign_payload,
)
from tracewarden_api.commercial.plans import active_plan_row
from tracewarden_api.models import Invoice, PaymentTransaction, Subscription, UsageRecord

from .conftest import auth

NOW = datetime(2026, 3, 15, 12, 0, tzinfo=UTC)
SECRET = "test-webhook-secret"


@pytest.fixture
def active_tenant(app, tenants):
    """Alpha on the Developer plan, active, with a fresh billing period."""
    factory = app.state.session_factory
    tenant = tenants["alpha"]
    with factory() as session:
        plan = active_plan_row(session, "developer")
        assert plan is not None
        subscription = subscriptions.start_subscription(
            session, tenant_id=tenant.org.id, plan=plan, now=NOW - timedelta(days=1)
        )
        subscriptions.mark_payment_succeeded(session, subscription, NOW - timedelta(days=1))
        session.commit()
    return tenant


def _subscription(app, tenant_id: str) -> Subscription:
    with app.state.session_factory() as session:
        row = session.scalar(select(Subscription).where(Subscription.tenant_id == tenant_id))
        assert row is not None
        return row


def test_local_provider_conforms_to_protocol(app):
    with app.state.session_factory() as session:
        provider = LocalPaymentProvider(session, SECRET)
        assert isinstance(provider, PaymentProvider)


# ---- Dodo Payments (Svix-signed webhooks, REST checkout) --------------------

DODO_SECRET = base64.b64encode(b"dodo-test-webhook-secret-32-bytes!!").decode()


def _dodo_provider(**kwargs):
    kwargs.setdefault("webhook_secret", f"whsec_{DODO_SECRET}")
    kwargs.setdefault("api_key", None)
    return DodoPaymentsProvider(**kwargs)


# ---- PayStack (HMAC-SHA512-signed webhooks, REST checkout) ------------------


def _paystack_provider(**kwargs):
    kwargs.setdefault("secret_key", "sk_test_dummy")
    return PaystackProvider(**kwargs)


def test_paystack_provider_conforms_to_protocol():
    provider = _paystack_provider()
    assert isinstance(provider, PaymentProvider)
    assert provider.name == "paystack"


def test_paystack_unavailable_without_credentials(monkeypatch):
    monkeypatch.delenv("PAYSTACK_SECRET_KEY", raising=False)
    provider = PaystackProvider()
    with pytest.raises(ProviderUnavailable, match="PAYSTACK_SECRET_KEY"):
        provider.get_invoice("ref_x")


def test_paystack_webhook_verification_is_real_offline():
    """HMAC-SHA512 hex verification with only the secret key."""
    provider = _paystack_provider()
    payload = json.dumps(
        {
            "event": "charge.success",
            "data": {"reference": "tw_t1_dev_abc", "amount": 4900, "status": "success",
                     "metadata": {"tenant_id": "t1", "invoice_id": "inv-1"}},
        },
        sort_keys=True,
    ).encode()
    header = provider.sign_webhook(payload)
    verified = provider.verify_webhook(payload, header)
    assert verified.event_type == "charge.success"
    assert verified.event_id == "tw_t1_dev_abc"

    with pytest.raises(WebhookVerificationError):
        tampered = bytearray(payload)
        tampered[-2] = ord("9")
        provider.verify_webhook(bytes(tampered), header)
    with pytest.raises(WebhookVerificationError):
        provider.verify_webhook(payload, "0" * 128)


def test_paystack_charge_is_checkout_first():
    provider = _paystack_provider()
    invoice = Invoice(
        tenant_id="t1", subscription_id=None, invoice_number="TW-0002",
        provider_invoice_id="tw_ref", status="open", total=4900, currency="usd",
        period_start=NOW, period_end=NOW,
    )
    with pytest.raises(PaymentProcessorError, match="checkout-first"):
        provider.charge(invoice=invoice, idempotency_key="pay:inv-2")


def test_paystack_rest_wiring_reaches_paystack_api(monkeypatch):
    """A real HTTPS round-trip: PayStack's API rejects an invalid key with a
    401 — proving the adapter talks to the real service."""
    monkeypatch.delenv("PAYSTACK_SECRET_KEY", raising=False)
    provider = _paystack_provider(secret_key="sk_test_invalid_key_for_wiring_check")
    try:
        with pytest.raises(PaymentProcessorError) as excinfo:
            provider.get_invoice("ref_invalid")
    except ProviderUnavailable as exc:  # offline environment: nothing to prove
        pytest.skip(f"PayStack API unreachable: {exc}")
    assert "401" in str(excinfo.value) or "4" in str(excinfo.value).split("with ")[1][:1]


def test_dodo_checkout_requires_product_mapping(monkeypatch):
    monkeypatch.delenv("DODO_API_KEY", raising=False)
    monkeypatch.delenv("DODO_PRODUCT_MAP", raising=False)
    dodo = _dodo_provider(api_key="sk_test_dummy")
    with pytest.raises(PaymentProcessorError, match="no Dodo product configured"):
        dodo.create_checkout(
            tenant_id="t1",
            plan_slug="developer",
            billing_interval="monthly",
            amount=4900,
            currency="usd",
            success_url="https://app.test/success",
            cancel_url="https://app.test/cancel",
        )


def test_dodo_webhook_verification_is_real_offline(monkeypatch):
    """Svix-style HMAC verification with only the webhook secret."""
    monkeypatch.delenv("DODO_WEBHOOK_SECRET", raising=False)
    dodo = _dodo_provider()
    payload = json.dumps(
        {
            "type": "payment.succeeded",
            "data": {"payment_id": "pay_123", "total_amount": 4900,
                     "metadata": {"tenant_id": "t1", "invoice_id": "inv-1"}},
        },
        sort_keys=True,
    ).encode()
    webhook_id = "msg_01Test"
    ts = str(int(datetime.now(UTC).timestamp()))
    header = dodo.sign_webhook(payload, webhook_id=webhook_id, timestamp=ts)
    verified = dodo.verify_webhook(payload, header, f"{webhook_id}|{ts}")
    assert verified.event_id == webhook_id
    assert verified.event_type == "payment.succeeded"

    with pytest.raises(WebhookVerificationError):
        tampered = bytearray(payload)
        tampered[-2] = ord("9")
        dodo.verify_webhook(bytes(tampered), header, f"{webhook_id}|{ts}")
    with pytest.raises(WebhookVerificationError):
        stale = str(int(datetime.now(UTC).timestamp()) - 10_000)
        stale_header = dodo.sign_webhook(payload, webhook_id=webhook_id, timestamp=stale)
        dodo.verify_webhook(payload, stale_header, f"{webhook_id}|{stale}")


def test_dodo_charge_is_checkout_first(monkeypatch):
    """Dodo has no direct-charge API; the provider says so instead of faking."""
    monkeypatch.delenv("DODO_API_KEY", raising=False)
    dodo = _dodo_provider(api_key="sk_test_dummy")
    invoice = Invoice(
        tenant_id="t1", subscription_id=None, invoice_number="TW-0001",
        provider_invoice_id="pay_x", status="open", total=4900, currency="usd",
        period_start=NOW, period_end=NOW,
    )
    with pytest.raises(PaymentProcessorError, match="checkout-first"):
        dodo.charge(invoice=invoice, idempotency_key="pay:inv-1")


def test_dodo_rest_wiring_reaches_dodo_api(monkeypatch):
    """A real HTTPS round-trip: Dodo's API (or its edge) rejects an invalid
    key with a 4xx — proving the adapter talks to the real service."""
    monkeypatch.delenv("DODO_API_KEY", raising=False)
    dodo = _dodo_provider(api_key="sk_test_invalid_key_for_wiring_check")
    try:
        with pytest.raises(PaymentProcessorError) as excinfo:
            dodo.get_invoice("pay_invalid")
    except ProviderUnavailable as exc:  # offline environment: nothing to prove
        pytest.skip(f"Dodo API unreachable: {exc}")
    assert "4" in str(excinfo.value).split("with ")[1][:1]  # 401 or 403 from Dodo


def test_checkout_is_deterministic_shape(app, tenants):
    with app.state.session_factory() as session:
        provider = LocalPaymentProvider(session, SECRET)
        checkout = provider.create_checkout(
            tenant_id=tenants["alpha"].org.id,
            plan_slug="developer",
            billing_interval="monthly",
            amount=4900,
            currency="USD",
            success_url="https://app/success",
            cancel_url="https://app/cancel",
        )
        assert checkout.id.startswith("cs_local_")
        assert checkout.amount == 4900
        assert checkout.metadata["plan_slug"] == "developer"
        assert "success=https://app/success" in checkout.url


def test_webhook_signature_verification(app):
    with app.state.session_factory() as session:
        provider = LocalPaymentProvider(session, SECRET, now=NOW)
        payload = provider.webhook_payload("evt_1", "invoice.payment_succeeded", {"invoice_id": "i1"})
        header, _ts = provider.sign(payload)
        verified = provider.verify_webhook(payload, header)
        assert verified.event_id == "evt_1"
        assert verified.event_type == "invoice.payment_succeeded"

        # Tampered payload is rejected.
        with pytest.raises(WebhookVerificationError):
            provider.verify_webhook(payload + b" ", header)

        # Replayed (stale) delivery is rejected.
        old = LocalPaymentProvider(session, SECRET, now=NOW - timedelta(hours=1))
        stale_header, _ = old.sign(payload)
        with pytest.raises(WebhookVerificationError):
            provider.verify_webhook(payload, stale_header)


def test_invoice_uses_catalog_price_and_overage(app, active_tenant):
    tenant = active_tenant
    factory = app.state.session_factory
    with factory() as session:
        plan = active_plan_row(session, "developer")
        subscription = session.scalar(
            select(Subscription).where(Subscription.tenant_id == tenant.org.id)
        )
        assert subscription is not None
        # Shrink the analyses quota to 2 so 5 units leave 3 in overage.
        plan.quotas = {**plan.quotas, "analyses": 2}
        session.flush()
        for i in range(5):
            session.add(
                UsageRecord(
                    tenant_id=tenant.org.id,
                    event_key=f"analysis.run:over-{i}",
                    metric="analysis_runs",
                    quantity=1,
                    occurred_at=NOW - timedelta(days=1),
                )
            )
        subscription.current_period_start = NOW - timedelta(days=30)
        subscription.current_period_end = NOW
        session.commit()
        invoice = billing.issue_invoice(session, subscription=subscription, now=NOW)
        session.commit()
        assert invoice.subtotal == plan.price_monthly
        assert invoice.overage_total == 3 * plan.metered_overage["analyses"]
        assert invoice.total == plan.price_monthly + 3
        assert invoice.invoice_number == "INV-202602-0001"
        # Idempotent: same period returns the same invoice.
        again = billing.issue_invoice(session, subscription=subscription, now=NOW)
        assert again.id == invoice.id


def test_pay_invoice_is_idempotent(app, active_tenant):
    tenant = active_tenant
    factory = app.state.session_factory
    with factory() as session:
        subscription = session.scalar(
            select(Subscription).where(Subscription.tenant_id == tenant.org.id)
        )
        assert subscription is not None
        subscription.current_period_start = NOW - timedelta(days=30)
        subscription.current_period_end = NOW
        session.commit()
        invoice = billing.issue_invoice(session, subscription=subscription, now=NOW)
        provider = LocalPaymentProvider(session, SECRET, now=NOW)
        first = billing.pay_invoice(session, invoice=invoice, provider=provider, now=NOW)
        session.commit()
        second = billing.pay_invoice(session, invoice=invoice, provider=provider, now=NOW)
        assert first.id == second.id
        assert invoice.status == "paid"
        assert session.query(PaymentTransaction).filter_by(invoice_id=invoice.id).count() == 1


def test_failed_payment_moves_subscription_to_past_due(app, active_tenant):
    tenant = active_tenant
    factory = app.state.session_factory
    with factory() as session:
        subscription = session.scalar(
            select(Subscription).where(Subscription.tenant_id == tenant.org.id)
        )
        assert subscription is not None
        subscription.current_period_start = NOW - timedelta(days=30)
        subscription.current_period_end = NOW
        session.commit()
        invoice = billing.issue_invoice(session, subscription=subscription, now=NOW)
        provider = LocalPaymentProvider(session, SECRET, now=NOW)
        billing.record_failed_payment(
            session,
            invoice=invoice,
            provider=provider,
            now=NOW,
            reason="card_declined",
            idempotency_key="fail-1",
        )
        session.commit()
        assert subscription.status == subscriptions.PAST_DUE
        assert invoice.status == "payment_failed"
        # Replaying the same key records nothing new.
        billing.record_failed_payment(
            session,
            invoice=invoice,
            provider=provider,
            now=NOW,
            reason="card_declined",
            idempotency_key="fail-1",
        )
        session.commit()
        assert session.query(PaymentTransaction).filter_by(invoice_id=invoice.id).count() == 1


def test_provider_webhook_paid_via_http(client, app, active_tenant):
    tenant = active_tenant
    factory = app.state.session_factory
    with factory() as session:
        subscription = session.scalar(
            select(Subscription).where(Subscription.tenant_id == tenant.org.id)
        )
        assert subscription is not None
        subscription.current_period_start = NOW - timedelta(days=30)
        subscription.current_period_end = NOW
        session.commit()
        invoice = billing.issue_invoice(session, subscription=subscription, now=NOW)
        invoice_id = invoice.id
        session.commit()
        provider = LocalPaymentProvider(session, "local-dev-webhook-secret")
        payload = provider.webhook_payload(
            "evt_paid",
            "invoice.payment_succeeded",
            {"invoice_id": invoice_id, "tenant_id": tenant.org.id},
        )
        header, _ = provider.sign(payload)

    resp = client.post(
        "/api/v1/billing/provider-webhooks/local",
        content=payload,
        headers={"X-Webhook-Signature": header, "Content-Type": "application/json"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["handled"] is True
    with factory() as session:
        assert session.get(Invoice, invoice_id).status == "paid"

    # Tampered body is rejected.
    bad = client.post(
        "/api/v1/billing/provider-webhooks/local",
        content=payload.replace(b"evt_paid", b"evt_evil"),
        headers={"X-Webhook-Signature": header, "Content-Type": "application/json"},
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "invalid-signature"


def test_invoice_history_endpoint(client, active_tenant):
    tenant = active_tenant
    client.post("/api/v1/billing/subscription/renew", headers=auth(tenant))
    listing = client.get("/api/v1/billing/invoices", headers=auth(tenant)).json()
    assert listing["total"] >= 1
    invoice = listing["items"][0]
    assert invoice["status"] == "paid"
    assert invoice["lines"][0]["metric"] == "subscription"
    detail = client.get(f"/api/v1/billing/invoices/{invoice['id']}", headers=auth(tenant))
    assert detail.status_code == 200
    assert detail.json()["invoice_number"] == invoice["invoice_number"]


def test_usage_analytics_endpoint(client, active_tenant):
    tenant = active_tenant
    body = client.get("/api/v1/billing/usage", headers=auth(tenant)).json()
    assert body["plan"] == "developer"
    metrics = {m["metric"]: m for m in body["metrics"]}
    assert metrics["analyses"]["limit"] == 25000
    assert metrics["analyses"]["usage_metric"] == "analysis_runs"


def test_sign_payload_matches_header_format():
    timestamp = "1700000000"
    body = b'{"id":"evt"}'
    signature = sign_payload(SECRET, timestamp, body)
    assert signature.startswith("v1=")
    assert f"t={timestamp},{signature}" == f"t={timestamp},v1={signature.split('=')[1]}"


def test_paystack_webhook_marks_invoice_paid_via_http(client, app, active_tenant, monkeypatch):
    """Full payment pipeline: a correctly-signed PayStack charge.success marks
    the invoice paid, signed with the dashboard webhook signing secret
    (whsec_...). A tampered body is rejected."""
    from tracewarden_api.commercial.payments import PaystackProvider
    import hashlib
    import hmac as hmac_mod
    import json as json_mod

    tenant = active_tenant
    factory = app.state.session_factory
    with factory() as session:
        subscription = session.scalar(
            select(Subscription).where(Subscription.tenant_id == tenant.org.id)
        )
        assert subscription is not None
        subscription.current_period_start = NOW - timedelta(days=30)
        subscription.current_period_end = NOW
        session.commit()
        invoice = billing.issue_invoice(session, subscription=subscription, now=NOW)
        invoice_id = invoice.id
        session.commit()

    # The webhook carries the invoice/tenant in data.metadata, the way
    # PayStack checkout metadata round-trips them.
    reference = f"tw_test_{invoice_id[:8]}"
    payload = json_mod.dumps(
        {
            "event": "charge.success",
            "data": {
                "reference": reference,
                "amount": 4900,
                "status": "success",
                "metadata": {"tenant_id": tenant.org.id, "invoice_id": invoice_id},
            },
        }
    ).encode()
    secret = "whsec_test_webhook_signing_secret"
    signature = hmac_mod.new(secret.encode(), payload, hashlib.sha512).hexdigest()

    # Provider with only the secret key set must still verify a webhook-secret
    # signature; the router builds it from settings, which read the env.
    monkeypatch.setenv("PAYSTACK_WEBHOOK_SECRET", secret)
    resp = client.post(
        "/api/v1/billing/provider-webhooks/paystack",
        content=payload,
        headers={"x-paystack-signature": signature, "Content-Type": "application/json"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["handled"] is True, body
    assert body["detail"] in ("invoice paid", "already paid"), body

    with factory() as session:
        assert session.get(Invoice, invoice_id).status == "paid"

    # Tampered body is rejected outright.
    bad_payload = payload.replace(b"4900", b"1")
    bad_resp = client.post(
        "/api/v1/billing/provider-webhooks/paystack",
        content=bad_payload,
        headers={"x-paystack-signature": signature, "Content-Type": "application/json"},
    )
    assert bad_resp.status_code == 400
    with factory() as session:
        assert session.get(Invoice, invoice_id).status == "paid"  # unchanged
