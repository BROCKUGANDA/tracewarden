"""Commercial endpoints: plans, subscription, invoices, usage analytics, webhooks.

All tenant-scoped under ``/api/v1``. Plan prices are read from the seeded
catalog; nothing here hardcodes a price.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tracewarden_api.commercial import billing, subscriptions, webhooks
from tracewarden_api.commercial.webhook_security import validate_webhook_destination
from tracewarden_api.commercial.webhook_secrets import WebhookSecretCipher
from tracewarden_api.commercial.entitlements import (
    EntitlementContext,
    get_entitlements,
)
from tracewarden_api.commercial.payments import (
    DodoPaymentsProvider,
    PaystackProvider,
    LocalPaymentProvider,
    WebhookVerification,
    payment_provider_from_settings,
)
from tracewarden_api.commercial.plans import (
    QUOTA_METRICS,
    QUOTA_TO_USAGE_METRIC,
    PlanCatalog,
    SubscriptionPlan,
    active_plan_row,
    load_catalog,
)
from tracewarden_api.commercial.subscriptions import get_subscription, require_subscription
from tracewarden_api.config import Settings
from tracewarden_api.deps import (
    Principal,
    get_db,
    get_settings_dep,
    require_scope,
    require_role,
)
from tracewarden_api.models import (
    Invoice,
    Organization,
    Subscription,
    UsageRecord,
    WebhookDelivery,
    WebhookEndpoint,
)
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit, paginate
from tracewarden_api.schemas.common import Page

router = APIRouter(prefix="/billing", tags=["billing"])

DEFAULT_TENANT_PLAN = "research"


def _now() -> datetime:
    return datetime.now(UTC)


def _catalog(request: Request) -> PlanCatalog:
    cached = getattr(request.app.state, "plan_catalog", None)
    if cached is None:
        cached = load_catalog()
        request.app.state.plan_catalog = cached
    return cached


def _ensure_subscription(session: Session, tenant_id: str) -> Subscription:
    """Every tenant has a subscription: provision the default plan on first use."""
    subscription = subscriptions.ensure_subscription(
        session, tenant_id, default_slug=DEFAULT_TENANT_PLAN
    )
    session.commit()
    return subscription


# --- plans -----------------------------------------------------------------


class PlanOut(BaseModel):
    slug: str
    name: str
    tier: int
    description: str
    version: int
    currency: str
    price_monthly: int
    price_annual: int
    trial_days: int
    overage_allowed: bool
    quotas: dict
    metered_overage: dict
    entitlements: dict
    role_adjustments: dict


def _plan_out(plan: SubscriptionPlan) -> PlanOut:
    return PlanOut(
        slug=plan.slug,
        name=plan.name,
        tier=plan.tier,
        description=plan.description,
        version=plan.version,
        currency=plan.currency,
        price_monthly=plan.price_monthly,
        price_annual=plan.price_annual,
        trial_days=plan.trial_days,
        overage_allowed=plan.overage_allowed,
        quotas=plan.quotas,
        metered_overage=plan.metered_overage,
        entitlements=plan.entitlements,
        role_adjustments=plan.role_adjustments or {},
    )


@router.get("/plans", response_model=list[PlanOut])
def list_plans(
    request: Request,
    _principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> list[PlanOut]:
    catalog = _catalog(request)
    rows = session.scalars(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.is_active.is_(True))
        .order_by(SubscriptionPlan.tier)
    ).all()
    by_slug = {row.slug: row for row in rows}
    return [
        _plan_out(by_slug[plan.slug]) for plan in catalog.plans if plan.slug in by_slug
    ]


# --- subscription ----------------------------------------------------------


class SubscriptionOut(BaseModel):
    id: str
    plan_slug: str
    plan_version: int
    status: str
    effective_status: str
    billing_interval: str
    seats: int
    trial_ends_at: datetime | None
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool
    canceled_at: datetime | None
    past_due_since: datetime | None
    dunning_attempts: int


def _subscription_out(subscription: Subscription) -> SubscriptionOut:
    now = _now()
    return SubscriptionOut(
        id=subscription.id,
        plan_slug=subscription.plan_slug,
        plan_version=subscription.plan_version,
        status=subscription.status,
        effective_status=subscriptions.effective_status(subscription, now),
        billing_interval=subscription.billing_interval,
        seats=subscription.seats,
        trial_ends_at=subscription.trial_ends_at,
        current_period_start=subscription.current_period_start,
        current_period_end=subscription.current_period_end,
        cancel_at_period_end=subscription.cancel_at_period_end,
        canceled_at=subscription.canceled_at,
        past_due_since=subscription.past_due_since,
        dunning_attempts=subscription.dunning_attempts,
    )


@router.get("/subscription", response_model=SubscriptionOut)
def get_current_subscription(
    principal: Principal = Depends(require_scope()), session: Session = Depends(get_db)
) -> SubscriptionOut:
    return _subscription_out(_ensure_subscription(session, principal.tenant_id))


class SubscribeRequest(BaseModel):
    plan_slug: str = Field(min_length=1, max_length=32)
    billing_interval: str = Field(default="monthly", pattern="^(monthly|annual)$")
    seats: int = Field(default=1, ge=1)
    success_url: str = "https://app.tracewarden.dev/billing/success"
    cancel_url: str = "https://app.tracewarden.dev/billing/plans"

    @field_validator("success_url", "cancel_url")
    @classmethod
    def _absolute_checkout_url(cls, value: str) -> str:
        from urllib.parse import urlparse

        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("checkout URLs must be absolute http(s) URLs")
        return value


class SubscribeResponse(BaseModel):
    subscription: SubscriptionOut
    checkout_id: str
    checkout_url: str


@router.post("/subscription", response_model=SubscribeResponse, status_code=201)
def subscribe(
    body: SubscribeRequest,
    request: Request,
    principal: Principal = Depends(require_role("owner")),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> SubscribeResponse:
    plan = active_plan_row(session, body.plan_slug)
    if plan is None:
        raise ProblemError(
            422, "unknown-plan", "Invalid plan", detail=f"Unknown plan: {body.plan_slug}"
        )
    now = _now()
    existing = get_subscription(session, principal.tenant_id)
    provider = payment_provider_from_settings(settings, session)
    amount = plan.price_annual if body.billing_interval == "annual" else plan.price_monthly
    checkout = provider.create_checkout(
        tenant_id=principal.tenant_id,
        plan_slug=plan.slug,
        billing_interval=body.billing_interval,
        amount=amount,
        currency=plan.currency,
        success_url=body.success_url,
        cancel_url=body.cancel_url,
        metadata={"seats": body.seats},
    )
    if existing is None:
        subscription = subscriptions.start_subscription(
            session,
            tenant_id=principal.tenant_id,
            plan=plan,
            now=now,
            interval=body.billing_interval,
            seats=body.seats,
            provider_customer_id=f"cus_local_{principal.tenant_id[:8]}",
            provider_subscription_id=f"sub_local_{checkout.id[-12:]}",
        )
        action = "subscription.create"
    elif existing.status == subscriptions.EXPIRED:
        # A lapsed trial upgrades or pays instead of dead-ending.
        subscription = subscriptions.resubscribe(
            session,
            existing,
            plan,
            now,
            interval=body.billing_interval,
            seats=body.seats,
        )
        action = "subscription.resubscribe"
    else:
        subscription = existing
        subscriptions.change_plan(session, subscription, plan, now)
        subscription.billing_interval = body.billing_interval
        subscription.seats = body.seats
        action = "subscription.change_plan"
    audit(
        session, request, principal, action=action, resource_type="subscription",
        resource_id=subscription.id, detail={"plan": plan.slug},
    )
    session.commit()
    return SubscribeResponse(
        subscription=_subscription_out(subscription),
        checkout_id=checkout.id,
        checkout_url=checkout.url,
    )


class CancelRequest(BaseModel):
    at_period_end: bool = True


@router.post("/subscription/cancel", response_model=SubscriptionOut)
def cancel_subscription(
    body: CancelRequest,
    request: Request,
    principal: Principal = Depends(require_role("owner")),
    session: Session = Depends(get_db),
) -> SubscriptionOut:
    subscription = require_subscription(session, principal.tenant_id)
    now = _now()
    subscriptions.cancel(subscription, now, at_period_end=body.at_period_end)
    audit(
        session, request, principal, action="subscription.cancel", resource_type="subscription",
        resource_id=subscription.id, detail={"at_period_end": body.at_period_end},
    )
    session.commit()
    return _subscription_out(subscription)


@router.post("/subscription/resume", response_model=SubscriptionOut)
def resume_subscription(
    request: Request,
    principal: Principal = Depends(require_role("owner")),
    session: Session = Depends(get_db),
) -> SubscriptionOut:
    subscription = require_subscription(session, principal.tenant_id)
    subscriptions.uncancel(subscription, _now())
    audit(
        session, request, principal, action="subscription.resume", resource_type="subscription",
        resource_id=subscription.id,
    )
    session.commit()
    return _subscription_out(subscription)


@router.post("/subscription/renew", response_model=SubscriptionOut)
def renew_subscription(
    request: Request,
    principal: Principal = Depends(require_role("owner")),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> SubscriptionOut:
    """Issue the period invoice and charge it (renewal / dunning retry)."""
    subscription = require_subscription(session, principal.tenant_id)
    now = _now()
    invoice = billing.issue_invoice(session, subscription=subscription, now=now)
    provider = payment_provider_from_settings(settings, session)
    billing.pay_invoice(
        session, invoice=invoice, provider=provider, now=now,
        idempotency_key=f"renew:{invoice.id}:{subscription.dunning_attempts}",
        max_dunning_attempts=settings.dunning_max_attempts,
    )
    audit(
        session, request, principal, action="subscription.renew", resource_type="subscription",
        resource_id=subscription.id, detail={"invoice": invoice.invoice_number},
    )
    session.commit()
    if invoice.status == "paid":
        _send_invoice_email(session, invoice, failed=False)
    elif invoice.status in ("failed", "past_due"):
        _send_invoice_email(session, invoice, failed=True)
    return _subscription_out(subscription)


# --- entitlements ----------------------------------------------------------


class EntitlementsOut(BaseModel):
    plan: str
    plan_version: int
    role: str
    subscription_status: str
    period_start: datetime
    period_end: datetime
    features: list[str]
    quotas: dict
    usage: dict
    remaining: dict


@router.get("/entitlements", response_model=EntitlementsOut)
def entitlements(
    ctx: EntitlementContext = Depends(get_entitlements),
) -> EntitlementsOut:
    return EntitlementsOut(
        plan=ctx.plan.slug,
        plan_version=ctx.plan.version,
        role=ctx.role_slug,
        subscription_status=ctx.subscription.status,
        period_start=ctx.period_start,
        period_end=ctx.period_end,
        features=ctx.features(),
        quotas={metric: ctx.quota_limit(metric) for metric in QUOTA_METRICS}
        | {
            "retention_days": ctx.quota_limit("retention_days"),
            "seats": ctx.quota_limit("seats"),
        },
        usage=ctx.usage,
        remaining={metric: ctx.remaining(metric) for metric in QUOTA_METRICS},
    )


# --- invoices --------------------------------------------------------------


class InvoiceLineOut(BaseModel):
    description: str
    metric: str
    quantity: int
    unit_amount: int
    amount: int


class InvoiceOut(BaseModel):
    id: str
    invoice_number: str
    plan_slug: str
    status: str
    currency: str
    subtotal: int
    overage_total: int
    total: int
    period_start: datetime
    period_end: datetime
    due_at: datetime | None
    paid_at: datetime | None
    lines: list[InvoiceLineOut]
    provider_invoice_id: str | None


def _invoice_out(invoice: Invoice) -> InvoiceOut:
    return InvoiceOut(
        id=invoice.id,
        invoice_number=invoice.invoice_number,
        plan_slug=invoice.plan_slug,
        status=invoice.status,
        currency=invoice.currency,
        subtotal=invoice.subtotal,
        overage_total=invoice.overage_total,
        total=invoice.total,
        period_start=invoice.period_start,
        period_end=invoice.period_end,
        due_at=invoice.due_at,
        paid_at=invoice.paid_at,
        lines=[InvoiceLineOut(**line) for line in invoice.line_items],
        provider_invoice_id=invoice.provider_invoice_id,
    )


@router.get("/invoices", response_model=Page[InvoiceOut])
def list_invoices(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: str | None = None,
) -> Page[InvoiceOut]:
    stmt = select(Invoice).where(Invoice.tenant_id == principal.tenant_id)
    if status is not None:
        stmt = stmt.where(Invoice.status == status)
    stmt = stmt.order_by(Invoice.period_start.desc())
    return paginate(session, stmt, limit=limit, offset=offset, schema=InvoiceOut, mapper=_invoice_out)


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(
    invoice_id: str,
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> InvoiceOut:
    invoice = session.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == principal.tenant_id)
    )
    if invoice is None:
        raise ProblemError(404, "invoice-not-found", "Not Found", detail="Unknown invoice.")
    return _invoice_out(invoice)


# --- usage analytics -------------------------------------------------------

# Which product routes consume which quota metric (the enforcement hook).
METERED_ROUTES = {
    "analyses": "POST /api/v1/traces/analysis",
    "ingestions": "POST /api/v1/traces",
    "exports": "GET /api/v1/audit/export, GET /api/v1/usage/reconciliation/export",
}


class UsageMetricOut(BaseModel):
    metric: str
    label: str
    usage_metric: str
    quantity: int
    limit: int | None
    remaining: int | None
    percent_used: float | None


class UsageAnalyticsOut(BaseModel):
    plan: str
    subscription_status: str
    period_start: datetime
    period_end: datetime
    metrics: list[UsageMetricOut]
    total_events: int


@router.get("/usage", response_model=UsageAnalyticsOut)
def usage_analytics(
    ctx: EntitlementContext = Depends(get_entitlements),
    session: Session = Depends(get_db),
) -> UsageAnalyticsOut:
    labels = (ctx.plan.entitlements or {}).get("metric_labels", {})
    metrics: list[UsageMetricOut] = []
    for metric in QUOTA_METRICS:
        limit = ctx.plan.quotas.get(metric)
        used = ctx.usage.get(metric, 0)
        metrics.append(
            UsageMetricOut(
                metric=metric,
                label=labels.get(metric, metric.replace("_", " ").title()),
                usage_metric=QUOTA_TO_USAGE_METRIC[metric],
                quantity=used,
                limit=limit,
                remaining=ctx.remaining(metric),
                percent_used=None if limit is None else round(100 * used / limit, 1) if limit else None,
            )
        )
    return UsageAnalyticsOut(
        plan=ctx.plan.slug,
        subscription_status=ctx.subscription.status,
        period_start=ctx.period_start,
        period_end=ctx.period_end,
        metrics=metrics,
        total_events=sum(m.quantity for m in metrics),
    )


class ReconciliationMetricOut(BaseModel):
    metric: str
    recorded: int
    quota: int | None
    overage: int
    billable_units: int
    overage_price: int
    overage_amount: int
    event_count: int


class ReconciliationOut(BaseModel):
    tenant_id: str
    plan: str
    period_start: datetime
    period_end: datetime
    metrics: list[ReconciliationMetricOut]
    total_overage_amount: int


@router.get("/usage/reconciliation", response_model=ReconciliationOut)
def usage_reconciliation(
    ctx: EntitlementContext = Depends(get_entitlements),
    session: Session = Depends(get_db),
) -> ReconciliationOut:
    """Metered usage versus plan quota, with the billable overage computed."""
    rows = session.execute(
        select(UsageRecord.metric, func.sum(UsageRecord.quantity), func.count(UsageRecord.id))
        .where(
            UsageRecord.tenant_id == ctx.tenant_id,
            UsageRecord.occurred_at >= ctx.period_start,
            UsageRecord.occurred_at < ctx.period_end,
        )
        .group_by(UsageRecord.metric)
    ).all()
    totals = {m: (int(q or 0), int(c or 0)) for m, q, c in rows}
    metrics: list[ReconciliationMetricOut] = []
    total_overage_amount = 0
    for metric in QUOTA_METRICS:
        recorded, events = totals.get(QUOTA_TO_USAGE_METRIC[metric], (0, 0))
        quota = ctx.plan.quotas.get(metric)
        overage = max(recorded - quota, 0) if quota is not None else 0
        price = (ctx.plan.metered_overage or {}).get(metric, 0)
        amount = overage * price
        total_overage_amount += amount
        metrics.append(
            ReconciliationMetricOut(
                metric=metric,
                recorded=recorded,
                quota=quota,
                overage=overage,
                billable_units=overage if price else 0,
                overage_price=price,
                overage_amount=amount,
                event_count=events,
            )
        )
    return ReconciliationOut(
        tenant_id=ctx.tenant_id,
        plan=ctx.plan.slug,
        period_start=ctx.period_start,
        period_end=ctx.period_end,
        metrics=metrics,
        total_overage_amount=total_overage_amount,
    )


# --- webhook endpoints -----------------------------------------------------


class WebhookEndpointOut(BaseModel):
    id: str
    url: str
    description: str
    events: list[str]
    is_active: bool
    secret_prefix: str
    secret_rotated_at: datetime | None
    delivery_secret_configured: bool


class WebhookEndpointCreated(WebhookEndpointOut):
    secret: str = Field(description="Signing secret, shown once.")


class WebhookEndpointCreate(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    events: list[str] = Field(min_length=1)
    description: str = ""

    @field_validator("url")
    @classmethod
    def url_must_be_safe(cls, value: str) -> str:
        return validate_webhook_destination(value)


class WebhookEndpointUpdate(BaseModel):
    url: str | None = Field(default=None, min_length=8, max_length=2048)
    events: list[str] | None = None
    is_active: bool | None = None
    description: str | None = None

    @field_validator("url")
    @classmethod
    def url_must_be_safe(cls, value: str | None) -> str | None:
        return validate_webhook_destination(value) if value is not None else None


def _endpoint_out(endpoint: WebhookEndpoint) -> WebhookEndpointOut:
    return WebhookEndpointOut(
        id=endpoint.id,
        url=endpoint.url,
        description=endpoint.description,
        events=list(endpoint.events),
        is_active=endpoint.is_active,
        secret_prefix=endpoint.secret_prefix,
        secret_rotated_at=endpoint.secret_rotated_at,
        delivery_secret_configured=endpoint.secret_ciphertext is not None,
    )


def _tenant_endpoint(session: Session, tenant_id: str, endpoint_id: str) -> WebhookEndpoint:
    endpoint = session.scalar(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == endpoint_id, WebhookEndpoint.tenant_id == tenant_id
        )
    )
    if endpoint is None:
        raise ProblemError(404, "webhook-not-found", "Not Found", detail="Unknown endpoint.")
    return endpoint


@router.get("/webhook-events", response_model=dict[str, str])
def list_webhook_events(_principal: Principal = Depends(require_scope())) -> dict[str, str]:
    return webhooks.EVENT_CATALOG


@router.get("/webhook-endpoints", response_model=list[WebhookEndpointOut])
def list_webhook_endpoints(
    principal: Principal = Depends(require_scope()), session: Session = Depends(get_db)
) -> list[WebhookEndpointOut]:
    return [_endpoint_out(e) for e in webhooks.list_endpoints(session, principal.tenant_id)]


@router.post("/webhook-endpoints", response_model=WebhookEndpointCreated, status_code=201)
def create_webhook_endpoint(
    body: WebhookEndpointCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> WebhookEndpointCreated:
    endpoint, secret = webhooks.create_endpoint(
        session,
        tenant_id=principal.tenant_id,
        url=body.url,
        events=body.events,
        secret_cipher=WebhookSecretCipher(settings.webhook_secret_encryption_key),
        description=body.description,
    )
    audit(
        session, request, principal, action="webhook.endpoint_create", resource_type="webhook",
        resource_id=endpoint.id, detail={"events": endpoint.events},
    )
    session.commit()
    return WebhookEndpointCreated(**_endpoint_out(endpoint).model_dump(), secret=secret)


@router.patch("/webhook-endpoints/{endpoint_id}", response_model=WebhookEndpointOut)
def update_webhook_endpoint(
    endpoint_id: str,
    body: WebhookEndpointUpdate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> WebhookEndpointOut:
    endpoint = _tenant_endpoint(session, principal.tenant_id, endpoint_id)
    webhooks.subscribe(
        session,
        endpoint,
        events=body.events,
        url=body.url,
        is_active=body.is_active,
        description=body.description,
    )
    audit(
        session, request, principal, action="webhook.endpoint_update", resource_type="webhook",
        resource_id=endpoint.id,
    )
    session.commit()
    return _endpoint_out(endpoint)


class RotatedSecretOut(BaseModel):
    id: str
    secret: str
    secret_prefix: str


@router.post("/webhook-endpoints/{endpoint_id}/rotate-secret", response_model=RotatedSecretOut)
def rotate_webhook_secret(
    endpoint_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> RotatedSecretOut:
    endpoint = _tenant_endpoint(session, principal.tenant_id, endpoint_id)
    secret = webhooks.rotate_secret(
        session,
        endpoint,
        secret_cipher=WebhookSecretCipher(settings.webhook_secret_encryption_key),
        now=_now(),
    )
    audit(
        session, request, principal, action="webhook.secret_rotate", resource_type="webhook",
        resource_id=endpoint.id,
    )
    session.commit()
    return RotatedSecretOut(id=endpoint.id, secret=secret, secret_prefix=endpoint.secret_prefix)


@router.delete("/webhook-endpoints/{endpoint_id}", status_code=204)
def delete_webhook_endpoint(
    endpoint_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> Response:
    endpoint = _tenant_endpoint(session, principal.tenant_id, endpoint_id)
    session.delete(endpoint)
    audit(
        session, request, principal, action="webhook.endpoint_delete", resource_type="webhook",
        resource_id=endpoint_id,
    )
    session.commit()
    return Response(status_code=204)


class DeliveryOut(BaseModel):
    id: str
    endpoint_id: str
    event_type: str
    idempotency_key: str
    status: str
    attempt_count: int
    max_attempts: int
    next_attempt_at: datetime | None
    last_attempt_at: datetime | None
    delivered_at: datetime | None
    dead_lettered_at: datetime | None
    last_status_code: int | None
    last_error: str | None


def _delivery_out(delivery: WebhookDelivery) -> DeliveryOut:
    return DeliveryOut(
        id=delivery.id,
        endpoint_id=delivery.endpoint_id,
        event_type=delivery.event_type,
        idempotency_key=delivery.idempotency_key,
        status=delivery.status,
        attempt_count=delivery.attempt_count,
        max_attempts=delivery.max_attempts,
        next_attempt_at=delivery.next_attempt_at,
        last_attempt_at=delivery.last_attempt_at,
        delivered_at=delivery.delivered_at,
        dead_lettered_at=delivery.dead_lettered_at,
        last_status_code=delivery.last_status_code,
        last_error=delivery.last_error,
    )


@router.get("/webhook-deliveries", response_model=list[DeliveryOut])
def list_webhook_deliveries(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    dead_letter: bool = False,
) -> list[DeliveryOut]:
    rows = (
        webhooks.dead_letters(session, principal.tenant_id)
        if dead_letter
        else webhooks.delivery_history(session, principal.tenant_id, limit=limit)
    )
    return [_delivery_out(row) for row in rows]


@router.post("/webhook-deliveries/{delivery_id}/replay", response_model=DeliveryOut)
def replay_webhook_delivery(
    delivery_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> DeliveryOut:
    delivery = session.scalar(
        select(WebhookDelivery).where(
            WebhookDelivery.id == delivery_id, WebhookDelivery.tenant_id == principal.tenant_id
        )
    )
    if delivery is None:
        raise ProblemError(404, "delivery-not-found", "Not Found", detail="Unknown delivery.")
    webhooks.replay_dead_letter(session, delivery, now=_now())
    audit(
        session, request, principal, action="webhook.delivery_replay", resource_type="webhook_delivery",
        resource_id=delivery.id,
    )
    session.commit()
    return _delivery_out(delivery)


# --- provider webhooks -----------------------------------------------------


class ProviderEventOut(BaseModel):
    event_id: str
    event_type: str
    handled: bool
    detail: str

@router.post("/provider-webhooks/{provider}", response_model=ProviderEventOut)
async def provider_webhook(
    provider: str,
    request: Request,
    signature: str | None = Header(default=None, alias="X-Webhook-Signature"),
    webhook_id: str | None = Header(default=None, alias="Webhook-Id"),
    webhook_timestamp: str | None = Header(default=None, alias="Webhook-Timestamp"),
    webhook_signature: str | None = Header(default=None, alias="Webhook-Signature"),
    paystack_signature: str | None = Header(default=None, alias="x-paystack-signature"),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> ProviderEventOut:
    """Receive a payment-provider webhook, verifying its signature.

    ``local`` uses the ``t=<ts>,v1=<hmac>`` scheme in ``X-Webhook-Signature``
    and ``dodo`` the Svix scheme
    (``Webhook-Id``/``Webhook-Timestamp``/``Webhook-Signature``). Replayed or
    tampered payloads are rejected with 400.
    """
    if provider not in ("local", "dodo", "paystack"):
        raise ProblemError(
            404, "unknown-provider", "Not Found", detail=f"Unknown provider: {provider}"
        )
    body = await request.body()
    now = _now()
    try:
        if provider == "dodo":
            if not webhook_signature or not webhook_id or not webhook_timestamp:
                raise ValueError("missing Webhook-Id / Webhook-Timestamp / Webhook-Signature headers")
            verified = DodoPaymentsProvider(
                session=session, mode=settings.dodo_mode
            ).verify_webhook(
                body,
                webhook_signature,
                f"{webhook_id}|{webhook_timestamp}",
            )
            # Normalize Dodo events onto the internal billing event names and
            # surface invoice_id from the payment metadata.
            verified = WebhookVerification(
                event_id=verified.event_id,
                event_type={
                    "payment.succeeded": "invoice.payment_succeeded",
                    "payment.failed": "invoice.payment_failed",
                }.get(verified.event_type, verified.event_type),
                payload=verified.payload,
            )
            obj = (verified.payload.get("data") or {}) if isinstance(verified.payload, dict) else {}
            if isinstance(obj, dict) and "invoice_id" not in obj:
                metadata = obj.get("metadata") or {}
                if "invoice_id" in metadata:
                    obj["invoice_id"] = metadata["invoice_id"]
        elif provider == "paystack":
            if not paystack_signature:
                raise ValueError("missing x-paystack-signature header")
            verified = PaystackProvider(
                secret_key=settings.paystack_secret_key or None,
                public_key=settings.paystack_public_key or None,
                webhook_secret=settings.paystack_webhook_secret or None,
                session=session,
            ).verify_webhook(body, paystack_signature)
            # Normalize PayStack events onto the internal billing event names;
            # charge.success carries tenant/invoice in data.metadata.
            verified = WebhookVerification(
                event_id=verified.event_id,
                event_type={
                    "charge.success": "invoice.payment_succeeded",
                }.get(verified.event_type, "billing.unhandled"),
                payload=verified.payload,
            )
            obj = (verified.payload.get("data") or {}) if isinstance(verified.payload, dict) else {}
            if isinstance(obj, dict):
                metadata = obj.get("metadata") or {}
                if "invoice_id" in metadata and "invoice_id" not in obj:
                    obj["invoice_id"] = metadata["invoice_id"]
                if "tenant_id" in metadata and not verified.payload.get("tenant_id"):
                    verified.payload["tenant_id"] = metadata["tenant_id"]
        elif provider == "local":
            if not signature:
                raise ValueError("missing signature")
            verified = LocalPaymentProvider(
                session, settings.webhook_signing_secret or "local-dev", now=now
            ).verify_webhook(body, signature)
    except ValueError as exc:
        raise ProblemError(
            400, "invalid-signature", "Bad Request", detail=str(exc)
        ) from exc
    tenant_id = verified.payload.get("tenant_id") or (
        (verified.payload.get("data") or {}).get("object") or {}
    ).get("tenant_id")
    if not tenant_id:
        raise ProblemError(
            400, "missing-tenant", "Bad Request", detail="Event does not identify a tenant."
        )
    handled, detail, invoice = _apply_provider_event(
        session,
        verified.event_type,
        verified.payload,
        _now(),
        max_dunning_attempts=settings.dunning_max_attempts,
        provider_event_id=verified.event_id,
    )
    from tracewarden_api.services.audit import record_audit

    record_audit(
        session,
        tenant_id=tenant_id,
        action="billing.provider_webhook",
        resource_type="payment_event",
        resource_id=verified.event_id,
        request_id=getattr(request.state, "request_id", None),
        detail={"type": verified.event_type},
    )
    # Queue email in the same transaction as the provider event. The worker
    # can deliver it only after this state transition commits.
    if handled and invoice is not None and detail in ("invoice paid", "payment failure recorded"):
        _send_invoice_email(
            session,
            invoice,
            failed=verified.event_type == "invoice.payment_failed",
        )
    session.commit()
    return ProviderEventOut(
        event_id=verified.event_id,
        event_type=verified.event_type,
        handled=handled,
        detail=detail,
    )


def _apply_provider_event(
    session: Session,
    event_type: str,
    payload: dict,
    now: datetime,
    *,
    max_dunning_attempts: int = subscriptions.DEFAULT_MAX_DUNNING_ATTEMPTS,
    provider_event_id: str | None = None,
) -> tuple[bool, str, Invoice | None]:
    """Apply a verified provider event to billing state; idempotent per invoice.

    Returns (handled, detail, invoice) — invoice is set when the event
    resolved to one, so callers can send transactional email after commit.
    """
    data = payload.get("data") or {}
    # invoice_id placement differs by provider: the local provider wraps it in
    # data.object; PayStack/Dodo carry it in data.metadata (hoisted onto data
    # by the webhook normalizer) or directly on data.
    candidates = [
        data.get("object") or {},
        data,
        data.get("metadata") or {},
        payload,
    ]
    invoice_id = next(
        (c.get("invoice_id") for c in candidates if c.get("invoice_id")), None
    )
    if event_type in ("invoice.payment_succeeded", "invoice.payment_failed"):
        invoice = session.get(Invoice, invoice_id) if invoice_id else None
        if invoice is None:
            return False, "unknown invoice", None
        if event_type == "invoice.payment_succeeded":
            if invoice.status == "paid":
                return True, "already paid", invoice
            invoice.status = "paid"
            invoice.paid_at = now
            subscription = (
                session.get(Subscription, invoice.subscription_id)
                if invoice.subscription_id
                else None
            )
            if subscription is not None:
                subscriptions.mark_payment_succeeded(session, subscription, now)
            return True, "invoice paid", invoice
        if invoice.status == "paid":
            return True, "already paid", invoice
        subscription = (
            session.get(Subscription, invoice.subscription_id) if invoice.subscription_id else None
        )
        if subscription is not None:
            subscriptions.mark_payment_failed(
                session,
                subscription,
                now,
                max_attempts=max_dunning_attempts,
            )
        return True, "payment failure recorded", invoice
    if event_type == "customer.subscription.deleted":
        # Like invoice_id: providers carry tenant_id in different places
        # (data.object, data.metadata, or the payload itself).
        tenant_id = next(
            (c.get("tenant_id") for c in candidates if c.get("tenant_id")), None
        )
        subscription = get_subscription(session, tenant_id) if tenant_id else None
        if subscription is None:
            return False, "unknown subscription", None
        subscriptions.cancel(subscription, now, at_period_end=False)
        org = session.get(Organization, tenant_id) if tenant_id else None
        if org is not None:
            from tracewarden_api.services import email as email_service

            cancel_ctx = {
                "organization_name": org.name,
                "reason": "canceled at the payment provider",
                "ended_at": now.strftime("%d %b %Y"),
            }
            cancel_event_id = provider_event_id or f"subscription-{subscription.id}"
            recipients = email_service.billing_recipients(session, tenant_id)
            email_service.send_async(
                "subscription_canceled",
                recipients,
                cancel_ctx,
                db=session,
                tenant_id=tenant_id,
                idempotency_key=f"{cancel_event_id}:subscription-canceled:member",
            )
            email_service.owner_notify(
                "subscription_canceled",
                cancel_ctx,
                db=session,
                tenant_id=tenant_id,
                idempotency_key=f"{cancel_event_id}:subscription-canceled:owner",
            )
        return True, "subscription canceled", None
    return False, f"unhandled event type: {event_type}", None


def _billing_email_ctx(session: Session, invoice: Invoice) -> dict:
    """Context for invoice emails; best-effort, never raises."""
    try:
        org = session.get(Organization, invoice.tenant_id)
        plan = load_catalog().get(invoice.plan_slug)
        return {
            "invoice_number": invoice.invoice_number,
            "total": invoice.total,
            "currency": invoice.currency,
            "organization_name": getattr(org, "name", ""),
            "plan_name": getattr(plan, "name", invoice.plan_slug) if plan else invoice.plan_slug,
            "period_end": invoice.period_end.strftime("%d %b %Y") if invoice.period_end else "",
        }
    except Exception:  # noqa: BLE001 — email is best-effort
        return {
            "invoice_number": invoice.invoice_number,
            "total": invoice.total,
            "currency": invoice.currency,
        }


def _send_invoice_email(session: Session, invoice: Invoice | None, *, failed: bool) -> None:
    if invoice is None:
        return
    from tracewarden_api.services import email as email_service

    recipients = email_service.billing_recipients(session, invoice.tenant_id)
    if not recipients:
        return
    status = "failed" if failed else "paid"
    email_service.send_async(
        "payment_failed" if failed else "invoice_paid",
        recipients,
        _billing_email_ctx(session, invoice),
        db=session,
        tenant_id=invoice.tenant_id,
        idempotency_key=f"invoice:{invoice.id}:{status}",
    )


__all__ = ["METERED_ROUTES", "router"]
