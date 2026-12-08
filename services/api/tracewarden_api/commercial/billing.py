"""Billing: invoice issuance from plan catalog prices + overage, and payment application.

All amounts are minor currency units (cents). Prices come from the seeded
``subscription_plans`` rows, never from code.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tracewarden_api.commercial.entitlements import period_usage
from tracewarden_api.commercial.payments import PaymentProvider
from tracewarden_api.commercial.plans import (
    QUOTA_METRICS,
    QUOTA_TO_USAGE_METRIC,
    SubscriptionPlan,
    plan_row_for_subscription,
)
from tracewarden_api.commercial.subscriptions import (
    DEFAULT_MAX_DUNNING_ATTEMPTS,
    mark_payment_failed,
    mark_payment_succeeded,
)
from tracewarden_api.models import Invoice, PaymentTransaction, Subscription, UsageRecord
from tracewarden_api.problems import ProblemError


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _period_label(start: datetime) -> str:
    return _utc(start).strftime("%Y%m")


def next_invoice_number(session: Session, tenant_id: str, start: datetime) -> str:
    prefix = f"INV-{_period_label(start)}-"
    count = session.scalar(
        select(func.count())
        .select_from(Invoice)
        .where(Invoice.tenant_id == tenant_id, Invoice.invoice_number.like(f"{prefix}%"))
    )
    return f"{prefix}{int(count or 0) + 1:04d}"


def overage_for_period(
    session: Session, *, tenant_id: str, plan: SubscriptionPlan, start: datetime, end: datetime
) -> tuple[dict[str, int], int]:
    """Billable overage per metric and its total, from usage records.

    Usage up to the quota is included in the base price; every unit beyond is
    priced with the plan's ``metered_overage``. A metric with no price is not
    billed (the quota check already blocks it).
    """
    usage = period_usage(session, tenant_id=tenant_id, period_start=start, period_end=end)
    overage: dict[str, int] = {}
    total = 0
    prices = plan.metered_overage or {}
    for metric in QUOTA_METRICS:
        limit = plan.quotas.get(metric)
        price = prices.get(metric)
        if limit is None or price is None:
            continue
        excess = max(usage.get(metric, 0) - limit, 0)
        if excess:
            overage[metric] = excess
            total += excess * price
    return overage, total


def issue_invoice(
    session: Session,
    *,
    subscription: Subscription,
    now: datetime,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
) -> Invoice:
    """Issue (or return the existing) invoice for a billing period."""
    start = _utc(period_start or subscription.current_period_start)
    end = _utc(period_end or subscription.current_period_end)
    existing = session.scalar(
        select(Invoice).where(
            Invoice.tenant_id == subscription.tenant_id,
            Invoice.period_start == start,
            Invoice.period_end == end,
        )
    )
    if existing is not None:
        return existing
    plan = plan_row_for_subscription(session, subscription.plan_slug, subscription.plan_version)
    if plan is None:
        raise ProblemError(
            409, "plan-unavailable", "Conflict", detail=f"Plan '{subscription.plan_slug}' is gone."
        )
    base = plan.price_annual if subscription.billing_interval == "annual" else plan.price_monthly
    lines: list[dict] = [
        {
            "description": f"{plan.name} plan ({subscription.billing_interval})",
            "metric": "subscription",
            "quantity": 1,
            "unit_amount": base,
            "amount": base,
        }
    ]
    overage, overage_total = overage_for_period(
        session, tenant_id=subscription.tenant_id, plan=plan, start=start, end=end
    )
    for metric, quantity in overage.items():
        price = plan.metered_overage[metric]
        lines.append(
            {
                "description": f"{metric} overage",
                "metric": metric,
                "quantity": quantity,
                "unit_amount": price,
                "amount": quantity * price,
            }
        )
    invoice = Invoice(
        tenant_id=subscription.tenant_id,
        invoice_number=next_invoice_number(session, subscription.tenant_id, start),
        subscription_id=subscription.id,
        plan_slug=plan.slug,
        status="open",
        currency=plan.currency,
        subtotal=base,
        overage_total=overage_total,
        total=base + overage_total,
        period_start=start,
        period_end=end,
        due_at=now,
        line_items=lines,
        provider_invoice_id=f"in_local_{_period_label(start)}_{subscription.id[:8]}",
    )
    session.add(invoice)
    session.flush()
    return invoice


def mark_overage_billable(
    session: Session, *, tenant_id: str, plan: SubscriptionPlan, start: datetime, end: datetime
) -> int:
    """Flag usage records beyond quota as billable (so reconciliation is auditable)."""
    updated = 0
    for metric in QUOTA_METRICS:
        limit = plan.quotas.get(metric)
        if limit is None:
            continue
        records = session.scalars(
            select(UsageRecord)
            .where(
                UsageRecord.tenant_id == tenant_id,
                UsageRecord.metric == QUOTA_TO_USAGE_METRIC[metric],
                UsageRecord.occurred_at >= start,
                UsageRecord.occurred_at < end,
            )
            .order_by(UsageRecord.occurred_at, UsageRecord.id)
        ).all()
        cumulative = 0
        for record in records:
            cumulative += record.quantity
            should_bill = cumulative > limit
            if record.billable != should_bill:
                record.billable = should_bill
                updated += 1
    if updated:
        session.flush()
    return updated


def pay_invoice(
    session: Session,
    *,
    invoice: Invoice,
    provider: PaymentProvider,
    now: datetime,
    idempotency_key: str | None = None,
    max_dunning_attempts: int = DEFAULT_MAX_DUNNING_ATTEMPTS,
) -> PaymentTransaction:
    """Charge an invoice and advance the subscription, idempotently."""
    if invoice.status == "paid":
        existing = session.scalar(
            select(PaymentTransaction).where(
                PaymentTransaction.tenant_id == invoice.tenant_id,
                PaymentTransaction.invoice_id == invoice.id,
                PaymentTransaction.status == "succeeded",
            )
        )
        if existing is not None:
            return existing
        raise ProblemError(409, "invoice-paid", "Conflict", detail="Invoice already paid.")
    key = idempotency_key or f"pay:{invoice.id}"
    transaction = provider.charge(invoice=invoice, idempotency_key=key)
    subscription = (
        session.get(Subscription, invoice.subscription_id) if invoice.subscription_id else None
    )
    if transaction.status == "succeeded":
        invoice.status = "paid"
        invoice.paid_at = now
        if subscription is not None:
            mark_payment_succeeded(session, subscription, now)
    else:
        invoice.status = "payment_failed"
        if subscription is not None:
            mark_payment_failed(
                session, subscription, now, max_attempts=max_dunning_attempts
            )
    session.flush()
    return transaction


def record_failed_payment(
    session: Session,
    *,
    invoice: Invoice,
    provider: PaymentProvider,
    now: datetime,
    reason: str,
    idempotency_key: str,
    max_dunning_attempts: int = DEFAULT_MAX_DUNNING_ATTEMPTS,
) -> PaymentTransaction:
    """Record a failed attempt (declined card) without charging."""
    existing = session.scalar(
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
        provider=provider.name,
        provider_ref=idempotency_key,
        kind="payment",
        status="failed",
        amount=invoice.total,
        currency=invoice.currency,
        failure_reason=reason[:256],
    )
    session.add(transaction)
    invoice.status = "payment_failed"
    subscription = (
        session.get(Subscription, invoice.subscription_id) if invoice.subscription_id else None
    )
    if subscription is not None:
        mark_payment_failed(session, subscription, now, max_attempts=max_dunning_attempts)
    session.flush()
    return transaction


def invoice_history(session: Session, tenant_id: str, *, limit: int = 50) -> list[Invoice]:
    return list(
        session.scalars(
            select(Invoice)
            .where(Invoice.tenant_id == tenant_id)
            .order_by(Invoice.period_start.desc())
            .limit(limit)
        ).all()
    )


def billing_status_counts(session: Session, tenant_id: str) -> dict[str, int]:
    rows = session.execute(
        select(Invoice.status, func.count())
        .where(Invoice.tenant_id == tenant_id)
        .group_by(Invoice.status)
    ).all()
    counts: dict[str, int] = defaultdict(int)
    for status, count in rows:
        counts[status] += int(count)
    return dict(counts)


__all__ = [
    "billing_status_counts",
    "invoice_history",
    "issue_invoice",
    "mark_overage_billable",
    "next_invoice_number",
    "overage_for_period",
    "pay_invoice",
    "record_failed_payment",
]
