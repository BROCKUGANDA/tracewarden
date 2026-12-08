"""Payment provider adapters.

``PaymentProvider`` is the protocol the billing service talks to. Two
implementations exist:

* ``LocalPaymentProvider`` - deterministic, in-process; records state in the
  database and returns signed, Stripe-shaped payloads. Used in tests and local
  development where no real processor is reachable.
* ``StripePaymentProvider`` - Stripe over its REST API (``httpx``). Enabled
  when ``STRIPE_SECRET_KEY`` is set; webhook signature verification works
  offline with only ``STRIPE_WEBHOOK_SECRET``. Without credentials every
  method raises ``ProviderUnavailable`` rather than faking a payment.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol, runtime_checkable

from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.models import Invoice, PaymentTransaction


class ProviderUnavailable(RuntimeError):
    """A real provider is not configured in this environment."""


class WebhookVerificationError(ValueError):
    """A provider webhook failed signature or payload verification."""


@dataclass(frozen=True)
class CheckoutSession:
    id: str
    url: str
    amount: int
    currency: str
    plan_slug: str
    billing_interval: str
    expires_at: datetime
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WebhookVerification:
    """Result of verifying a provider webhook."""

    event_id: str
    event_type: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class ProviderInvoice:
    id: str
    tenant_id: str
    amount_due: int
    amount_paid: int
    currency: str
    status: str
    period_start: datetime
    period_end: datetime
    lines: list[dict[str, Any]] = field(default_factory=list)


@runtime_checkable
class PaymentProvider(Protocol):
    name: str

    def create_checkout(
        self,
        *,
        tenant_id: str,
        plan_slug: str,
        billing_interval: str,
        amount: int,
        currency: str,
        success_url: str,
        cancel_url: str,
        metadata: dict[str, Any] | None = None,
    ) -> CheckoutSession: ...

    def verify_webhook(self, payload: bytes, signature: str, timestamp: str | None = None) -> WebhookVerification: ...

    def get_invoice(self, provider_invoice_id: str) -> ProviderInvoice: ...

    def charge(self, *, invoice: Invoice, idempotency_key: str) -> PaymentTransaction: ...

    def refund(self, *, transaction: PaymentTransaction, amount: int | None = None) -> PaymentTransaction: ...


SIGNATURE_VERSION = "v1"
DEFAULT_TOLERANCE_SECONDS = 300


def sign_payload(secret: str, timestamp: str, payload: bytes) -> str:
    """Stripe-style signature: ``v1=HMAC-SHA256(secret, "<timestamp>.<payload>")``."""
    signed = f"{timestamp}.".encode() + payload
    digest = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return f"{SIGNATURE_VERSION}={digest}"


def parse_signature_header(header: str) -> tuple[str | None, list[str]]:
    """Split ``t=<ts>,v1=<sig>,v1=<sig2>`` into a timestamp and signatures."""
    timestamp: str | None = None
    signatures: list[str] = []
    for part in header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t":
            timestamp = value
        elif key == SIGNATURE_VERSION:
            signatures.append(value)
    return timestamp, signatures


def _parse_timestamp(value: str | None) -> int:
    try:
        return int(value or "")
    except ValueError as exc:
        raise WebhookVerificationError("invalid webhook timestamp") from exc


class LocalPaymentProvider:
    """Deterministic provider that records its state in the database."""

    name = "local"

    def __init__(self, session: Session, secret: str, *, now: datetime | None = None) -> None:
        self._session = session
        self._secret = secret
        self._now = now

    def clock(self) -> datetime:
        return self._now or datetime.now(UTC)

    def create_checkout(
        self,
        *,
        tenant_id: str,
        plan_slug: str,
        billing_interval: str,
        amount: int,
        currency: str,
        success_url: str,
        cancel_url: str,
        metadata: dict[str, Any] | None = None,
    ) -> CheckoutSession:
        session_id = f"cs_local_{secrets.token_hex(12)}"
        merged = {"tenant_id": tenant_id, "plan_slug": plan_slug, **(metadata or {})}
        return CheckoutSession(
            id=session_id,
            url=f"https://checkout.local.test/{session_id}?success={success_url}&cancel={cancel_url}",
            amount=amount,
            currency=currency,
            plan_slug=plan_slug,
            billing_interval=billing_interval,
            expires_at=self.clock(),
            metadata=merged,
        )

    def webhook_payload(self, event_id: str, event_type: str, data: dict[str, Any]) -> bytes:
        """Build a Stripe-shaped event body, for tests and local flows."""
        return json.dumps(
            {
                "id": event_id,
                "object": "event",
                "type": event_type,
                "created": int(self.clock().timestamp()),
                "data": {"object": data},
            },
            sort_keys=True,
        ).encode()

    def sign(self, payload: bytes, timestamp: str | None = None) -> tuple[str, str]:
        """Return (signature header, timestamp) for a payload."""
        ts = timestamp or str(int(self.clock().timestamp()))
        return f"t={ts},{sign_payload(self._secret, ts, payload)}", ts

    def verify_webhook(
        self,
        payload: bytes,
        signature: str,
        timestamp: str | None = None,
        *,
        tolerance_seconds: int = DEFAULT_TOLERANCE_SECONDS,
        now: datetime | None = None,
    ) -> WebhookVerification:
        header_ts, signatures = parse_signature_header(signature)
        ts = header_ts or timestamp
        if not signatures or not ts:
            raise WebhookVerificationError("missing signature")
        # Replay protection: reject stale or future timestamps.
        moment = now or self.clock()
        delta = abs(moment.timestamp() - _parse_timestamp(ts))
        if tolerance_seconds and delta > tolerance_seconds:
            raise WebhookVerificationError("webhook timestamp outside tolerance")
        expected = sign_payload(self._secret, ts, payload)
        expected_digest = expected.split("=", 1)[1]
        if not any(hmac.compare_digest(expected_digest, sig) for sig in signatures):
            raise WebhookVerificationError("signature mismatch")
        try:
            event = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise WebhookVerificationError("invalid webhook payload") from exc
        return WebhookVerification(
            event_id=str(event.get("id")),
            event_type=str(event.get("type")),
            payload=event,
        )

    def get_invoice(self, provider_invoice_id: str) -> ProviderInvoice:
        invoice = self._session.scalar(
            select(Invoice).where(Invoice.provider_invoice_id == provider_invoice_id)
        )
        if invoice is None:
            raise ProviderUnavailable(f"unknown local invoice: {provider_invoice_id}")
        return ProviderInvoice(
            id=provider_invoice_id,
            tenant_id=invoice.tenant_id,
            amount_due=invoice.total,
            amount_paid=invoice.total if invoice.status == "paid" else 0,
            currency=invoice.currency,
            status=invoice.status,
            period_start=invoice.period_start,
            period_end=invoice.period_end,
            lines=list(invoice.line_items),
        )

    def charge(self, *, invoice: Invoice, idempotency_key: str) -> PaymentTransaction:
        """Charge an invoice once per idempotency key; replays return the first result."""
        existing = self._session.scalar(
            select(PaymentTransaction).where(
                PaymentTransaction.tenant_id == invoice.tenant_id,
                PaymentTransaction.provider_ref == idempotency_key,
            )
        )
        if existing is not None:
            return existing
        transaction = PaymentTransaction(
            tenant_id=invoice.tenant_id,
            invoice_id=invoice.id,
            provider=self.name,
            provider_ref=idempotency_key,
            kind="payment",
            status="succeeded",
            amount=invoice.total,
            currency=invoice.currency,
            detail={"invoice_number": invoice.invoice_number},
        )
        self._session.add(transaction)
        self._session.flush()
        return transaction

    def refund(self, *, transaction: PaymentTransaction, amount: int | None = None) -> PaymentTransaction:
        existing = self._session.scalar(
            select(PaymentTransaction).where(
                PaymentTransaction.tenant_id == transaction.tenant_id,
                PaymentTransaction.provider_ref == f"refund:{transaction.provider_ref}",
            )
        )
        if existing is not None:
            return existing
        refund = PaymentTransaction(
            tenant_id=transaction.tenant_id,
            invoice_id=transaction.invoice_id,
            provider=self.name,
            provider_ref=f"refund:{transaction.provider_ref}",
            kind="refund",
            status="succeeded",
            amount=amount if amount is not None else transaction.amount,
            currency=transaction.currency,
            detail={"refunded_transaction": transaction.provider_ref},
        )
        self._session.add(refund)
        self._session.flush()
        return refund


class PaymentProcessorError(RuntimeError):
    """The payment provider rejected an operation (declined card, bad request)."""


class StripePaymentProvider:
    """Stripe over its REST API, via ``httpx``.

    Enabled when ``STRIPE_SECRET_KEY`` is configured (constructor argument or
    environment). Without credentials every method raises
    ``ProviderUnavailable`` — nothing is faked. ``verify_webhook`` needs only
    ``STRIPE_WEBHOOK_SECRET`` (``whsec_...``) and works fully offline.

    REST mapping:

    * ``create_checkout``  -> ``POST /v1/checkout/sessions`` (subscription mode)
    * ``verify_webhook``   -> ``Stripe-Signature: t=<ts>,v1=<sig>`` header,
      HMAC-SHA256 over ``"<ts>.<body>"`` (same scheme :func:`sign_payload` uses)
    * ``get_invoice``      -> ``GET /v1/invoices/{id}``
    * ``charge``           -> ``POST /v1/payment_intents`` with an
      ``Idempotency-Key`` header
    * ``refund``           -> ``POST /v1/refunds`` against the original intent

    API errors (declined card, invalid request) raise
    :class:`PaymentProcessorError`; network failures raise
    :class:`ProviderUnavailable`.
    """

    name = "stripe"

    BASE_URL = "https://api.stripe.com/v1"
    TIMEOUT_SECONDS = 30.0

    def __init__(
        self,
        secret_key: str | None = None,
        webhook_secret: str | None = None,
        session: Session | None = None,
    ) -> None:
        import os

        self._secret_key = secret_key or os.environ.get("STRIPE_SECRET_KEY")
        self._webhook_secret = webhook_secret or os.environ.get("STRIPE_WEBHOOK_SECRET")
        self._session = session

    # -- configuration -----------------------------------------------------

    def _unavailable(self, operation: str) -> ProviderUnavailable:
        return ProviderUnavailable(
            f"Stripe is not configured in this environment (no credentials). "
            f"'{operation}' requires STRIPE_SECRET_KEY; see StripePaymentProvider.__doc__."
        )

    # -- REST plumbing -----------------------------------------------------

    def _post(self, path: str, form: dict[str, Any], idempotency_key: str | None = None) -> dict[str, Any]:
        return self._request("POST", path, form, idempotency_key)

    def _get(self, path: str) -> dict[str, Any]:
        return self._request("GET", path, None, None)

    def _request(
        self,
        method: str,
        path: str,
        form: dict[str, Any] | None,
        idempotency_key: str | None,
    ) -> dict[str, Any]:
        if not self._secret_key:
            raise self._unavailable(method.lower() + "_" + path.strip("/").split("/")[0])
        import httpx

        headers = {"Authorization": f"Bearer {self._secret_key}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            response = httpx.request(
                method,
                self.BASE_URL + path,
                data=form,
                headers=headers,
                timeout=self.TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"Stripe API unreachable: {exc}") from exc
        body = response.json() if response.content else {}
        if response.status_code >= 400:
            error = body.get("error", {})
            raise PaymentProcessorError(
                f"Stripe rejected '{path}' with {response.status_code}: "
                f"{error.get('type', 'unknown')}: {error.get('message', response.text[:200])}"
            )
        return body

    # -- PaymentProvider ---------------------------------------------------

    def create_checkout(
        self,
        *,
        tenant_id: str,
        plan_slug: str,
        billing_interval: str,
        amount: int,
        currency: str,
        success_url: str,
        cancel_url: str,
        metadata: dict[str, Any] | None = None,
    ) -> CheckoutSession:
        interval = "year" if billing_interval in {"yearly", "annual", "year"} else "month"
        form: dict[str, Any] = {
            "mode": "subscription",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "client_reference_id": tenant_id,
            "line_items[0][quantity]": 1,
            "line_items[0][price_data][currency]": currency.lower(),
            "line_items[0][price_data][unit_amount]": amount,
            "line_items[0][price_data][recurring][interval]": interval,
            "line_items[0][price_data][product_data][name]": f"TRACEWARDEN {plan_slug}",
        }
        merged = {"tenant_id": tenant_id, "plan_slug": plan_slug, **(metadata or {})}
        for key, value in merged.items():
            form[f"metadata[{key}]"] = str(value)
        body = self._post("/checkout/sessions", form)
        return CheckoutSession(
            id=str(body["id"]),
            url=str(body["url"]),
            amount=amount,
            currency=currency,
            plan_slug=plan_slug,
            billing_interval=billing_interval,
            expires_at=datetime.fromtimestamp(int(body.get("expires_at", 0)), UTC),
            metadata=merged,
        )

    def verify_webhook(
        self,
        payload: bytes,
        signature: str,
        timestamp: str | None = None,
        *,
        tolerance_seconds: int = DEFAULT_TOLERANCE_SECONDS,
        now: datetime | None = None,
    ) -> WebhookVerification:
        if not self._webhook_secret:
            raise self._unavailable("verify_webhook")
        header_ts, signatures = parse_signature_header(signature)
        ts = header_ts or timestamp
        if not signatures or not ts:
            raise WebhookVerificationError("missing signature")
        moment = now or datetime.now(UTC)
        delta = abs(moment.timestamp() - _parse_timestamp(ts))
        if tolerance_seconds and delta > tolerance_seconds:
            raise WebhookVerificationError("webhook timestamp outside tolerance")
        expected = sign_payload(self._webhook_secret, ts, payload)
        expected_digest = expected.split("=", 1)[1]
        if not any(hmac.compare_digest(expected_digest, sig) for sig in signatures):
            raise WebhookVerificationError("signature mismatch")
        try:
            event = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise WebhookVerificationError("invalid webhook payload") from exc
        return WebhookVerification(
            event_id=str(event.get("id")),
            event_type=str(event.get("type")),
            payload=event,
        )

    def get_invoice(self, provider_invoice_id: str) -> ProviderInvoice:
        body = self._get(f"/invoices/{provider_invoice_id}")
        metadata = body.get("metadata") or {}
        return ProviderInvoice(
            id=str(body["id"]),
            tenant_id=str(metadata.get("tenant_id", "")),
            amount_due=int(body.get("amount_due", 0)),
            amount_paid=int(body.get("amount_paid", 0)),
            currency=str(body.get("currency", "")),
            status=str(body.get("status", "")),
            period_start=datetime.fromtimestamp(int(body.get("period_start", 0)), UTC),
            period_end=datetime.fromtimestamp(int(body.get("period_end", 0)), UTC),
            lines=[dict(line) for line in body.get("lines", {}).get("data", [])],
        )

    def charge(self, *, invoice: Invoice, idempotency_key: str) -> PaymentTransaction:
        """Create and confirm a PaymentIntent for the invoice.

        Production use attaches the customer's saved payment method; with a
        test key the intent is created without one and reports
        ``requires_payment_method``, which maps to a failed transaction
        rather than an invented success.
        """
        form = {
            "amount": invoice.total,
            "currency": invoice.currency.lower(),
            "description": f"TRACEWARDEN invoice {invoice.invoice_number}",
            "metadata[invoice_id]": invoice.id,
            "metadata[tenant_id]": invoice.tenant_id,
        }
        body = self._post("/payment_intents", form, idempotency_key=idempotency_key)
        status = str(body.get("status", ""))
        succeeded = status == "succeeded"
        transaction = PaymentTransaction(
            tenant_id=invoice.tenant_id,
            invoice_id=invoice.id,
            provider=self.name,
            provider_ref=str(body.get("id", idempotency_key)),
            kind="payment",
            status="succeeded" if succeeded else "failed",
            amount=invoice.total,
            currency=invoice.currency,
            detail={
                "stripe_status": status,
                "client_secret": body.get("client_secret"),
                "invoice_number": invoice.invoice_number,
            },
            failure_reason=None if succeeded else f"stripe status: {status}",
        )
        if self._session is not None:
            self._session.add(transaction)
            self._session.flush()
        return transaction

    def refund(self, *, transaction: PaymentTransaction, amount: int | None = None) -> PaymentTransaction:
        form: dict[str, Any] = {"payment_intent": transaction.provider_ref}
        if amount is not None:
            form["amount"] = amount
        body = self._post("/refunds", form, idempotency_key=f"refund:{transaction.provider_ref}")
        refund = PaymentTransaction(
            tenant_id=transaction.tenant_id,
            invoice_id=transaction.invoice_id,
            provider=self.name,
            provider_ref=f"refund:{transaction.provider_ref}",
            kind="refund",
            status="succeeded" if body.get("status") == "succeeded" else "failed",
            amount=int(body.get("amount", amount if amount is not None else transaction.amount)),
            currency=transaction.currency,
            detail={"stripe_refund": str(body.get("id", ""))},
        )
        if self._session is not None:
            self._session.add(refund)
            self._session.flush()
        return refund


class DodoPaymentsProvider:
    """Dodo Payments over its REST API (``https://<mode>.dodopayments.com/v1``).

    Enabled when ``DODO_API_KEY`` is set (``sk_test_...``/``sk_live_...``;
    the key's mode selects the API host). Without credentials every REST
    method raises ``ProviderUnavailable`` — nothing is faked. Webhook
    verification needs only ``DODO_WEBHOOK_SECRET`` (``whsec_...``) and works
    fully offline: Dodo signs webhooks the Svix way (HMAC-SHA256, base64,
    over ``"<id>.<timestamp>.<body>"``).

    REST mapping:

    * ``create_checkout``  -> ``POST /checkouts`` with a ``product_cart``.
      Dodo charges pre-created products, not ad-hoc amounts, so the
      constructor (or ``DODO_PRODUCT_MAP`` JSON env) maps
      ``"<plan_slug>:<interval>"`` to a product id; a missing mapping is an
      error, not a silent fallback.
    * ``verify_webhook``   -> ``Webhook-Id`` / ``Webhook-Timestamp`` /
      ``Webhook-Signature`` headers (Svix scheme, see above).
    * ``get_invoice``      -> ``GET /payments/{id}`` (Dodo has payments, not
      Stripe-style invoices; metadata carries ``tenant_id``).
    * ``charge``           -> unsupported by design: Dodo is checkout-first.
      Payment confirmation arrives via the ``payment.succeeded`` webhook;
      call :meth:`verify_webhook` and apply the event. This raises
      :class:`PaymentProcessorError` rather than pretending to charge.
    * ``refund``           -> ``POST /refunds`` with the payment id.

    API errors raise :class:`PaymentProcessorError`; network failures raise
    :class:`ProviderUnavailable`.
    """

    name = "dodo"

    BASE_URLS = {
        "test": "https://test.dodopayments.com/v1",
        "live": "https://live.dodopayments.com/v1",
    }
    TIMEOUT_SECONDS = 30.0

    def __init__(
        self,
        api_key: str | None = None,
        webhook_secret: str | None = None,
        mode: str | None = None,
        session: Session | None = None,
        product_map: dict[str, str] | None = None,
    ) -> None:
        import json as _json
        import os

        self._api_key = api_key or os.environ.get("DODO_API_KEY")
        self._webhook_secret = webhook_secret or os.environ.get("DODO_WEBHOOK_SECRET")
        self._mode = mode or os.environ.get("DODO_MODE", "test")
        if self._mode not in self.BASE_URLS:
            raise ValueError(f"dodo mode must be one of {sorted(self.BASE_URLS)}")
        self._session = session
        raw_map = product_map
        if raw_map is None:
            raw = os.environ.get("DODO_PRODUCT_MAP", "")
            raw_map = _json.loads(raw) if raw.strip() else {}
        self._product_map = {str(k): str(v) for k, v in (raw_map or {}).items()}

    # -- configuration -----------------------------------------------------

    def _unavailable(self, operation: str) -> ProviderUnavailable:
        return ProviderUnavailable(
            f"Dodo Payments is not configured in this environment (no credentials). "
            f"'{operation}' requires DODO_API_KEY; see DodoPaymentsProvider.__doc__."
        )

    # -- REST plumbing -----------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self._api_key:
            raise self._unavailable(method.lower() + "_" + path.strip("/").split("/")[0])
        import httpx

        headers = {"Authorization": f"Bearer {self._api_key}"}
        try:
            response = httpx.request(
                method,
                self.BASE_URLS[self._mode] + path,
                json=json_body,
                headers=headers,
                timeout=self.TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"Dodo Payments API unreachable: {exc}") from exc
        try:
            body = response.json() if response.content else {}
        except ValueError:
            body = {"raw": response.text[:300]}
        if response.status_code >= 400:
            raise PaymentProcessorError(
                f"Dodo rejected '{path}' with {response.status_code}: "
                f"{str(body)[:300]}"
            )
        return body

    # -- webhook verification (Svix scheme, offline-capable) ---------------

    @staticmethod
    def _svix_sign(secret_bytes: bytes, content: bytes) -> str:
        import base64
        import hashlib
        import hmac

        return base64.b64encode(
            hmac.new(secret_bytes, content, hashlib.sha256).digest()
        ).decode()

    def sign_webhook(self, payload: bytes, *, webhook_id: str, timestamp: str) -> str:
        """Produce a ``Webhook-Signature`` header value (tests and local flows)."""
        import base64

        if not self._webhook_secret:
            raise self._unavailable("sign_webhook")
        secret = base64.b64decode(self._webhook_secret.removeprefix("whsec_"))
        content = f"{webhook_id}.{timestamp}.".encode() + payload
        return f"v1,{self._svix_sign(secret, content)}"

    def verify_webhook(
        self,
        payload: bytes,
        signature: str,
        timestamp: str | None = None,
        *,
        webhook_id: str | None = None,
        tolerance_seconds: int = DEFAULT_TOLERANCE_SECONDS,
        now: datetime | None = None,
    ) -> WebhookVerification:
        """Verify a Dodo webhook.

        ``signature`` is the ``Webhook-Signature`` header; ``timestamp`` is
        ``"<webhook-id>|<webhook-timestamp>"`` (both required by the Svix
        scheme Dodo uses).
        """
        import base64

        if not self._webhook_secret:
            raise self._unavailable("verify_webhook")
        if not timestamp or "|" not in timestamp:
            raise WebhookVerificationError(
                "dodo webhooks need '<webhook-id>|<webhook-timestamp>' as the timestamp argument"
            )
        webhook_id, ts = timestamp.split("|", 1)
        if not signature:
            raise WebhookVerificationError("missing signature")
        moment = now or datetime.now(UTC)
        try:
            delta = abs(moment.timestamp() - int(ts))
        except ValueError as exc:
            raise WebhookVerificationError("invalid webhook timestamp") from exc
        if tolerance_seconds and delta > tolerance_seconds:
            raise WebhookVerificationError("webhook timestamp outside tolerance")
        secret = base64.b64decode(self._webhook_secret.removeprefix("whsec_"))
        content = f"{webhook_id}.{ts}.".encode() + payload
        expected = self._svix_sign(secret, content)
        provided = [part.strip().removeprefix("v1,") for part in signature.split()]
        if not any(hmac.compare_digest(expected, sig) for sig in provided if sig):
            raise WebhookVerificationError("signature mismatch")
        try:
            event = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise WebhookVerificationError("invalid webhook payload") from exc
        return WebhookVerification(
            event_id=str(webhook_id),
            event_type=str(event.get("type")),
            payload=event,
        )

    # -- PaymentProvider ---------------------------------------------------

    def create_checkout(
        self,
        *,
        tenant_id: str,
        plan_slug: str,
        billing_interval: str,
        amount: int,
        currency: str,
        success_url: str,
        cancel_url: str,
        metadata: dict[str, Any] | None = None,
    ) -> CheckoutSession:
        product_id = self._product_map.get(f"{plan_slug}:{billing_interval}")
        if not product_id:
            raise PaymentProcessorError(
                f"no Dodo product configured for {plan_slug}:{billing_interval}; "
                f"create it in the Dodo dashboard and add "
                f"'{plan_slug}:{billing_interval}' -> product_id to DODO_PRODUCT_MAP"
            )
        merged = {"tenant_id": tenant_id, "plan_slug": plan_slug, **(metadata or {})}
        body = self._request(
            "POST",
            "/checkouts",
            {
                "product_cart": [{"product_id": product_id, "quantity": 1}],
                "return_url": success_url,
                "metadata": merged,
            },
        )
        return CheckoutSession(
            id=str(body.get("checkout_id", "")),
            url=str(body.get("payment_link", "")),
            amount=amount,
            currency=currency,
            plan_slug=plan_slug,
            billing_interval=billing_interval,
            expires_at=self._expires(body),
            metadata=merged,
        )

    @staticmethod
    def _expires(body: dict[str, Any]) -> datetime:
        raw = body.get("created_at")
        if raw:
            try:
                return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            except ValueError:
                pass
        return datetime.now(UTC)

    def get_invoice(self, provider_invoice_id: str) -> ProviderInvoice:
        body = self._request("GET", f"/payments/{provider_invoice_id}")
        metadata = body.get("metadata") or {}
        paid_at = body.get("paid_at") or body.get("created_at") or ""
        try:
            moment = datetime.fromisoformat(str(paid_at).replace("Z", "+00:00"))
        except ValueError:
            moment = datetime.now(UTC)
        status = str(body.get("status", ""))
        return ProviderInvoice(
            id=str(body.get("payment_id", provider_invoice_id)),
            tenant_id=str(metadata.get("tenant_id", "")),
            amount_due=int(body.get("total_amount", 0)),
            amount_paid=int(body.get("total_amount", 0)) if status == "succeeded" else 0,
            currency=str(body.get("currency", "")).lower(),
            status=status,
            period_start=moment,
            period_end=moment,
            lines=[dict(body.get("product_cart", {}) or {})],
        )

    def charge(self, *, invoice: Invoice, idempotency_key: str) -> PaymentTransaction:
        raise PaymentProcessorError(
            "Dodo Payments is checkout-first: confirmations arrive via the "
            "payment.succeeded webhook, not a direct charge API. Configure the "
            "webhook endpoint (POST /api/v1/billing/provider-webhooks/dodo) and "
            "let it apply the payment."
        )

    def refund(self, *, transaction: PaymentTransaction, amount: int | None = None) -> PaymentTransaction:
        body = self._request(
            "POST",
            "/refunds",
            {"payment_id": transaction.provider_ref, **({"amount": amount} if amount is not None else {})},
        )
        refund = PaymentTransaction(
            tenant_id=transaction.tenant_id,
            invoice_id=transaction.invoice_id,
            provider=self.name,
            provider_ref=f"refund:{transaction.provider_ref}",
            kind="refund",
            status="succeeded" if body.get("status") == "succeeded" else "failed",
            amount=int(body.get("amount", amount if amount is not None else transaction.amount)),
            currency=transaction.currency,
            detail={"dodo_refund": str(body.get("refund_id", ""))},
        )
        if self._session is not None:
            self._session.add(refund)
            self._session.flush()
        return refund


def payment_provider_from_settings(settings: Any, session: Session) -> PaymentProvider:
    """Build the configured payment provider (``TRACEWARDEN_PAYMENT_PROVIDER``).

    ``local`` (default) is deterministic and needs no credentials; ``dodo``
    and ``stripe`` call their real REST APIs and refuse to run without keys.
    """
    name = getattr(settings, "payment_provider", "local")
    if name == "dodo":
        return DodoPaymentsProvider(session=session)
    if name == "stripe":
        return StripePaymentProvider(session=session)
    if name == "local":
        return LocalPaymentProvider(session, settings.webhook_signing_secret or "local-dev")
    raise ValueError(f"unknown payment provider: {name}")


__all__ = [
    "CheckoutSession",
    "DEFAULT_TOLERANCE_SECONDS",
    "DodoPaymentsProvider",
    "LocalPaymentProvider",
    "PaymentProcessorError",
    "PaymentProvider",
    "ProviderInvoice",
    "ProviderUnavailable",
    "StripePaymentProvider",
    "WebhookVerification",
    "WebhookVerificationError",
    "parse_signature_header",
    "payment_provider_from_settings",
    "sign_payload",
]
