"""Branded transactional email (Resend).

OBSIDIAN SIGNAL email templates matching the product theme: obsidian
background, elevated card, signal-cyan accents, JetBrains-style mono for
identifiers. All templates render table-based HTML with inline styles
(email clients strip <style>), plus a plain-text alternative.

Tenant and operational emails are stored in a transactional outbox and sent by
the API lifespan worker. Provider errors are retried without replaying the
domain event; non-transactional callers retain a best-effort fallback.
"""

from __future__ import annotations

import hashlib
import html
import json
import logging
import re
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session as DbSession

from tracewarden_api.config import get_settings

logger = logging.getLogger("tracewarden.email")

RESEND_API_URL = "https://api.resend.com/emails"

# OBSIDIAN SIGNAL tokens (see apps/web design system).
BG = "#080B10"
CARD = "#101720"
CARD_2 = "#151F2B"
BORDER = "#243242"
TEXT = "#E9F0F7"
MUTED = "#98A9BA"
CYAN = "#42D6E8"
GREEN = "#5DD6A0"
RED = "#F16D79"
AMBER = "#F1B95B"

_STATUS_COLORS = {"paid": GREEN, "open": CYAN, "failed": RED, "past_due": AMBER}


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _money(total: int, currency: str) -> str:
    return f"{total / 100:,.2f} {currency}"


def _layout(title: str, body_html: str, footer_note: str) -> str:
    product_url = get_settings().public_app_url.rstrip("/")
    return f"""\
<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:{BG};">
<div style="display:none;max-height:0;overflow:hidden;">{title}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{BG};padding:32px 12px;">
<tr><td align="center">
  <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;">
    <tr><td style="padding:0 4px 18px 4px;">
      <span style="font-family:'Space Grotesk',Arial,sans-serif;font-size:16px;font-weight:700;letter-spacing:0.16em;color:{TEXT};">TRACEWARDEN</span>
      <span style="font-family:Arial,sans-serif;font-size:11px;color:{CYAN};letter-spacing:0.08em;">&#9679; SECURITY SIGNAL</span>
    </td></tr>
    <tr><td style="background:{CARD};border:1px solid {BORDER};border-radius:14px;padding:32px;">
      <h1 style="margin:0 0 16px 0;font-family:'Space Grotesk',Arial,sans-serif;font-size:21px;line-height:1.3;font-weight:600;color:{TEXT};">{_esc(title)}</h1>
      {body_html}
    </td></tr>
    <tr><td style="padding:18px 4px 0 4px;">
      <p style="margin:0;font-family:Arial,sans-serif;font-size:11.5px;line-height:1.6;color:{MUTED};">{footer_note}</p>
      <p style="margin:6px 0 0 0;font-family:Arial,sans-serif;font-size:11.5px;color:{MUTED};">
        <a href="{_esc(product_url)}" style="color:{CYAN};text-decoration:none;">TRACEWARDEN</a>
      </p>
      <p style="margin:8px 0 0 0;font-family:Arial,sans-serif;font-size:11.5px;color:{MUTED};">
        <a href="{_esc(product_url)}/developers/documentation" style="color:{CYAN};text-decoration:none;">API docs</a>
        &#183; <a href="{_esc(product_url)}/billing" style="color:{CYAN};text-decoration:none;">Billing</a>
        &#183; <a href="{_esc(product_url)}/developers/api-keys" style="color:{CYAN};text-decoration:none;">API keys</a>
      </p>
    </td></tr>
  </table>
</td></tr>
</table>
</body>
</html>"""


def _kv_table(rows: list[tuple[str, str]], mono_keys: bool = False) -> str:
    cells = "".join(
        f'<tr>'
        f'<td style="padding:7px 0;font-family:Arial,sans-serif;font-size:12.5px;color:{MUTED};width:42%;">{_esc(k)}</td>'
        f'<td style="padding:7px 0;font-family:{ "&#39;JetBrains Mono&#39;,Consolas,monospace" if mono_keys else "Arial,sans-serif" };font-size:12.5px;color:{TEXT};text-align:right;">{_esc(v)}</td>'
        f"</tr>"
        for k, v in rows
    )
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="background:{CARD_2};border:1px solid {BORDER};border-radius:10px;padding:14px 18px;margin:0 0 18px 0;">'
        f"{cells}</table>"
    )


def _paragraph(text: str) -> str:
    return f'<p style="margin:0 0 18px 0;font-family:Arial,sans-serif;font-size:13.5px;line-height:1.7;color:{MUTED};">{text}</p>'


def _button(href: str, label: str) -> str:
    return (
        f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 0 20px 0;"><tr>'
        f'<td style="background:{CYAN};border-radius:8px;">'
        f'<a href="{href}" style="display:inline-block;padding:11px 22px;font-family:Arial,sans-serif;font-size:13px;font-weight:700;color:{BG};text-decoration:none;">{_esc(label)}</a>'
        f"</td></tr></table>"
    )


# ---------------------------------------------------------------------------
# Templates: kind -> (subject, html, text)
# ---------------------------------------------------------------------------


def render(kind: str, ctx: dict[str, Any]) -> tuple[str, str, str]:
    """Render an email. Returns (subject, html, text). Never raises for known kinds."""
    product_url = get_settings().public_app_url.rstrip("/")

    if kind == "invoice_paid":
        number = ctx.get("invoice_number", "")
        status_color = _STATUS_COLORS.get("paid", GREEN)
        title = f"Payment received — invoice {number}"
        body = (
            _paragraph(f"We received your payment. Your <strong style=\"color:{TEXT};\">{ctx.get('plan_name', 'plan')}</strong> subscription is active through <strong style=\"color:{TEXT};\">{ctx.get('period_end', '')}</strong>.")
            + _kv_table(
                [
                    ("Invoice", number),
                    ("Amount", _money(ctx.get("total", 0), ctx.get("currency", "USD"))),
                    ("Status", "PAID"),
                    ("Organization", ctx.get("organization_name", "")),
                ]
            )
            + _button(f"{product_url}/billing", "View billing")
        )
        text = (
            f"Payment received — invoice {number}\n\n"
            f"Amount: {_money(ctx.get('total', 0), ctx.get('currency', 'USD'))}\n"
            f"Plan: {ctx.get('plan_name', '')} (active through {ctx.get('period_end', '')})\n"
            f"Organization: {ctx.get('organization_name', '')}\n\n"
            f"Manage billing: {product_url}/billing"
        )
        footer = "You receive billing notices because you are an owner or admin of this workspace."
        return title, _layout(title, body, footer), text

    if kind == "payment_failed":
        number = ctx.get("invoice_number", "")
        title = f"Payment failed — action needed on invoice {number}"
        attempts = ctx.get("attempt_count")
        attempt_note = f" (attempt {attempts} of {ctx.get('max_attempts', '?')})" if attempts else ""
        body = (
            _paragraph(f"A charge for your <strong style=\"color:{TEXT};\">{ctx.get('plan_name', 'plan')}</strong> subscription failed{attempt_note}. Your provider may retry automatically; you can also pay the open invoice now to avoid service interruption.")
            + _kv_table(
                [
                    ("Invoice", number),
                    ("Amount due", _money(ctx.get("total", 0), ctx.get("currency", "USD"))),
                    ("Status", "FAILED"),
                    ("Organization", ctx.get("organization_name", "")),
                ]
            )
            + _button(f"{product_url}/billing", "Pay invoice")
        )
        text = (
            f"Payment failed — invoice {number}\n\n"
            f"Amount due: {_money(ctx.get('total', 0), ctx.get('currency', 'USD'))}\n\n"
            f"Pay now: {product_url}/billing"
        )
        footer = "If you did not expect this, check the payment method on your account before retrying."
        return title, _layout(title, body, footer), text

    if kind == "credential_created":
        title = "New API credential created"
        body = (
            _paragraph(f"A new API credential <strong style=\"color:{TEXT};\">{_esc(ctx.get('name', ''))}</strong> was created for <strong style=\"color:{TEXT};\">{ctx.get('organization_name', '')}</strong> by {ctx.get('actor_email', 'a workspace admin')}. If this wasn't you, revoke it immediately.")
            + _kv_table(
                [
                    ("Credential", ctx.get("name", "")),
                    ("Key prefix", ctx.get("prefix", "")),
                    ("Scopes", ", ".join(ctx.get("scopes", [])) or "default"),
                    ("Expires", ctx.get("expires_at", "never")),
                ],
                mono_keys=True,
            )
            + _button(f"{product_url}/developers/api-keys", "Manage API keys")
        )
        text = (
            f"New API credential '{ctx.get('name', '')}' created (prefix {ctx.get('prefix', '')}).\n"
            f"Scopes: {', '.join(ctx.get('scopes', [])) or 'default'}\n"
            f"If this wasn't you, revoke it: {product_url}/developers/api-keys"
        )
        footer = "Credential secrets are shown once at creation and never emailed."
        return title, _layout(title, body, footer), text

    if kind == "member_invited":
        title = f"You've been invited to {ctx.get('organization_name', 'a TRACEWARDEN workspace')}"
        body = (
            _paragraph(f"{ctx.get('actor_email', 'A workspace admin')} invited you to the <strong style=\"color:{TEXT};\">{ctx.get('organization_name', '')}</strong> workspace as <strong style=\"color:{TEXT};\">{_esc(ctx.get('role', 'member'))}</strong>. Sign in with your TRACEWARDEN credential to accept.")
            + _button(f"{product_url}/login", "Open TRACEWARDEN")
        )
        text = (
            f"You've been invited to {ctx.get('organization_name', '')} as {ctx.get('role', 'member')}.\n"
            f"Sign in: {product_url}/login"
        )
        footer = "If you were not expecting this invitation you can ignore this email."
        return title, _layout(title, body, footer), text

    if kind == "access_request_received":
        # To the platform owner: someone asked for workspace access.
        title = f"Access request — {ctx.get('organization_name', '')}"
        body = (
            _paragraph(f"<strong style=\"color:{TEXT};\">{ctx.get('organization_name', '')}</strong> requested a TRACEWARDEN workspace.")
            + _kv_table(
                [
                    ("Organization", ctx.get("organization_name", "")),
                    ("Contact", ctx.get("contact_email", "")),
                    ("Requested", ctx.get("created_at", "")),
                ]
            )
            + _paragraph(
                f"<span style=\"font-family:'JetBrains Mono',Consolas,monospace;font-size:12px;color:{TEXT};\">Intended use:</span><br/>"
                f"<span style=\"font-family:Arial,sans-serif;font-size:13px;line-height:1.7;color:{MUTED};\">{_esc(ctx.get('intended_use', ''))}</span>"
            )
            + _button(f"{product_url}/developers/access-requests", "Review &amp; provision")
        )
        text = (
            f"Access request from {ctx.get('organization_name', '')} ({ctx.get('contact_email', '')}).\n"
            f"Intended use: {ctx.get('intended_use', '')}\n"
            f"Review: {product_url}/developers/access-requests"
        )
        footer = "Provision with the token-guarded API; see the operations runbook."
        return title, _layout(title, body, footer), text

    if kind == "access_request_confirmation":
        # To the requester: we heard you.
        title = "We received your TRACEWARDEN access request"
        body = (
            _paragraph(f"Thanks — your request for <strong style=\"color:{TEXT};\">{_esc(ctx.get('organization_name', ''))}</strong> is in review. The TRACEWARDEN team reviews requests personally and will email <strong style=\"color:{TEXT};\">{_esc(ctx.get('contact_email', ''))}</strong> when your workspace is ready.")
            + _kv_table(
                [
                    ("Organization", ctx.get("organization_name", "")),
                    ("Contact", ctx.get("contact_email", "")),
                    ("Status", "IN REVIEW"),
                ]
            )
            + _button(f"{product_url}/", "About TRACEWARDEN")
        )
        text = (
            f"We received your TRACEWARDEN access request for {ctx.get('organization_name', '')}.\n"
            f"We will email {ctx.get('contact_email', '')} when your workspace is ready."
        )
        footer = f"You requested this from {product_url}. If it wasn't you, ignore this email."
        return title, _layout(title, body, footer), text

    if kind == "welcome_provisioned":
        # To the new owner: their workspace exists and the credential is available securely.
        title = f"Your TRACEWARDEN workspace is ready — {ctx.get('organization_name', '')}"
        body = (
            _paragraph(f"Welcome aboard. Your <strong style=\"color:{TEXT};\">{_esc(ctx.get('plan_name', 'Developer'))}</strong> workspace is ready. Sign in to retrieve or rotate your API credential securely.")
            + _kv_table(
                [
                    ("Organization", ctx.get("organization_name", "")),
                    ("Plan", ctx.get("plan_name", "")),
                    ("Role", "owner"),
                ],
                mono_keys=False,
            )
            + _button(f"{product_url}/login", "Sign in to your workspace")
        )
        text = (
            f"Your TRACEWARDEN workspace is ready: {ctx.get('organization_name', '')}\n\n"
            f"Sign in: {product_url}/login\n"
            f"Docs: {product_url}/developers/documentation\n"
            "Retrieve or rotate your API credential securely after signing in."
        )
        footer = "This email contains no API credential. Never send wallet or API secrets by email."
        return title, _layout(title, body, footer), text

    if kind == "provisioned_notice":
        # To the platform owner: a request was approved and provisioned.
        title = f"Workspace provisioned — {ctx.get('organization_name', '')}"
        body = (
            _kv_table(
                [
                    ("Organization", ctx.get("organization_name", "")),
                    ("Owner", ctx.get("contact_email", "")),
                    ("Plan", ctx.get("plan_name", "")),
                    ("Credential prefix", ctx.get("prefix", "")),
                    ("Tenant ID", ctx.get("tenant_id", "")),
                ]
            )
            + _paragraph("The welcome email with the credential has been sent to the new owner.")
        )
        text = (
            f"Workspace provisioned: {ctx.get('organization_name', '')} "
            f"(owner {ctx.get('contact_email', '')}, plan {ctx.get('plan_name', '')})."
        )
        footer = "Provisioning audit trail: access_requests + audit_events."
        return title, _layout(title, body, footer), text

    if kind == "credential_revoked":
        title = f"API credential revoked — {ctx.get('name', '')}"
        body = (
            _paragraph(f"The credential <strong style=\"color:{TEXT};\">{_esc(ctx.get('name', ''))}</strong> was revoked for <strong style=\"color:{TEXT};\">{ctx.get('organization_name', '')}</strong> by {ctx.get('actor_email', 'a workspace admin')}. Any client still using it will receive 401 responses immediately.")
            + _kv_table(
                [
                    ("Credential", ctx.get("name", "")),
                    ("Key prefix", ctx.get("prefix", "")),
                    ("Revoked", ctx.get("revoked_at", "")),
                ],
                mono_keys=True,
            )
            + _button(f"{product_url}/developers/api-keys", "Review API keys")
        )
        text = (
            f"Credential '{ctx.get('name', '')}' (prefix {ctx.get('prefix', '')}) was revoked.\n"
            f"Review: {product_url}/developers/api-keys"
        )
        footer = "If you did not revoke this credential, review your workspace members now."
        return title, _layout(title, body, footer), text

    if kind == "subscription_canceled":
        title = "Subscription canceled"
        body = (
            _paragraph(f"The subscription for <strong style=\"color:{TEXT};\">{ctx.get('organization_name', '')}</strong> has been canceled{(' — ' + ctx.get('reason', '')) if ctx.get('reason') else ''}. Data is retained per your plan's retention policy; contact us to reactivate.")
            + _kv_table(
                [
                    ("Organization", ctx.get("organization_name", "")),
                    ("Status", "CANCELED"),
                    ("Ended", ctx.get("ended_at", "")),
                ]
            )
            + _button(f"{product_url}/billing", "Billing")
        )
        text = (
            f"Subscription canceled for {ctx.get('organization_name', '')}.\n"
            f"Manage billing: {product_url}/billing"
        )
        footer = "Reactivation keeps your traces, findings and verification history."
        return title, _layout(title, body, footer), text

    raise ValueError(f"unknown email kind: {kind}")


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------


def _resolve_recipients(recipients: list[str]) -> list[str]:
    settings = get_settings()
    override = settings.email_override_recipient.strip()
    if override:
        return [override]
    return [r for r in (r.strip() for r in recipients) if r]


_PREFERENCE_BY_EMAIL_KIND = {
    "credential_created": "security",
    "credential_revoked": "security",
    "welcome_provisioned": "security",
    "invoice_paid": "billing",
    "payment_failed": "billing",
    "subscription_canceled": "billing",
    "member_invited": "account_access",
    "trace_report_completed": "trace_reports",
    "subnet_registration": "subnet_operations",
    "subnet_emission_changed": "subnet_operations",
    "weights_submitted": "subnet_operations",
    "alpha_market_update": "market_updates",
    "samu_market_update": "market_updates",
}
_MANDATORY_PREFERENCE_TYPES = frozenset({"security", "billing"})


def filter_recipients_by_preference(
    db: DbSession | None,
    tenant_id: str | None,
    kind: str,
    recipients: list[str],
) -> list[str]:
    """Apply optional per-user notification preferences to tenant messages."""
    event_type = _PREFERENCE_BY_EMAIL_KIND.get(kind)
    if db is None or not tenant_id or not event_type or event_type in _MANDATORY_PREFERENCE_TYPES:
        return recipients

    from tracewarden_api.models import Membership, NotificationPreference, User

    normalized = {recipient.casefold() for recipient in recipients}
    preference_join = and_(
        NotificationPreference.tenant_id == tenant_id,
        NotificationPreference.user_id == User.id,
        NotificationPreference.event_type == event_type,
    )
    rows = db.execute(
        select(User.email, NotificationPreference.email_enabled)
        .join(Membership, Membership.user_id == User.id)
        .outerjoin(NotificationPreference, preference_join)
        .where(
            Membership.tenant_id == tenant_id,
            Membership.status == "active",
            User.is_active.is_(True),
            func.lower(User.email).in_(normalized),
        )
    ).all()
    configured = {
        email.casefold(): enabled for email, enabled in rows if enabled is not None
    }
    return [recipient for recipient in recipients if configured.get(recipient.casefold(), True)]


def send_async(
    kind: str,
    recipients: list[str],
    ctx: dict[str, Any],
    *,
    db: DbSession | None = None,
    tenant_id: str | None = None,
    idempotency_key: str | None = None,
) -> None:
    """Queue durable email when a DB session is available; otherwise send best-effort."""
    settings = get_settings()
    if str(getattr(settings, "environment", "")).casefold() == "production" and db is None:
        raise RuntimeError("production email must use the database-backed outbox")
    if db is not None:
        if not idempotency_key:
            raise ValueError("database-backed email requires a stable idempotency_key")
        queue_email(
            db,
            kind,
            recipients,
            ctx,
            tenant_id=tenant_id,
            idempotency_key=idempotency_key,
        )
        return
    targets = _resolve_recipients(filter_recipients_by_preference(db, tenant_id, kind, recipients))
    if not targets:
        logger.debug("email %s skipped: no recipients", kind)
        return

    try:
        safe_ctx = _sanitize_email_context(ctx)
        subject, html_body, text_body = render(kind, safe_ctx)
    except Exception:  # noqa: BLE001 — template bugs must not break callers
        logger.exception("email %s render failed", kind)
        return

    if not settings.resend_api_key:
        logger.debug("email %s skipped: RESEND_API_KEY not configured", kind)
        return
    if not settings.email_from.strip():
        logger.warning("email %s skipped: TRACEWARDEN_EMAIL_FROM not configured", kind)
        return

    payload = {
        "from": settings.email_from,
        "to": targets,
        "subject": subject,
        "html": html_body,
        "text": text_body,
    }
    # Reply-To points at the owner inbox so a customer reply reaches a person.
    reply_to = getattr(settings, "email_reply_to", "").strip()
    if reply_to:
        payload["reply_to"] = reply_to
    headers = {
        "Authorization": f"Bearer {settings.resend_api_key}",
        "Idempotency-Key": _email_dedupe_key(
            kind, ",".join(sorted(targets, key=str.casefold)), tenant_id, safe_ctx
        ),
    }

    def _deliver() -> None:
        try:
            with httpx.Client(timeout=10) as client:
                res = client.post(RESEND_API_URL, json=payload, headers=headers)
            if res.status_code >= 400:
                logger.warning("email %s send failed: %s %s", kind, res.status_code, res.text[:200])
        except Exception:  # noqa: BLE001
            logger.exception("email %s send error", kind)

    threading.Thread(target=_deliver, name=f"email-{kind}", daemon=True).start()


_SENSITIVE_EMAIL_KEYS = frozenset(
    {"api_key", "secret", "password", "token", "private_key", "mnemonic", "seed_phrase"}
)


def _sanitize_email_context(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _sanitize_email_context(item)
            for key, item in value.items()
            if str(key).casefold() not in _SENSITIVE_EMAIL_KEYS
        }
    if isinstance(value, list):
        return [_sanitize_email_context(item) for item in value]
    return value


def _email_dedupe_key(
    kind: str,
    recipient: str,
    tenant_id: str | None,
    context: dict[str, Any],
    event_key: str | None = None,
) -> str:
    canonical = json.dumps(
        {
            "kind": kind,
            "recipient": recipient.casefold(),
            "tenant_id": tenant_id,
            "event_key": event_key,
            "context": context if event_key is None else {},
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _enqueue_email(
    db: DbSession,
    *,
    tenant_id: str | None,
    kind: str,
    recipients: list[str],
    subject: str,
    html_body: str,
    text_body: str,
    context: dict[str, Any],
    idempotency_key: str | None = None,
) -> int:
    from tracewarden_api.models import EmailOutbox

    queued_keys = {
        row.dedupe_key for row in db.new if isinstance(row, EmailOutbox)
    }
    queued = 0
    for recipient in dict.fromkeys(address.casefold() for address in recipients):
        dedupe_key = _email_dedupe_key(kind, recipient, tenant_id, context, idempotency_key)
        if dedupe_key in queued_keys:
            continue
        exists = db.scalar(select(EmailOutbox.id).where(EmailOutbox.dedupe_key == dedupe_key))
        if exists:
            continue
        db.add(
            EmailOutbox(
                tenant_id=tenant_id,
                kind=kind,
                recipient=recipient,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                dedupe_key=dedupe_key,
                idempotency_key=f"tracewarden-{dedupe_key}",
                status="pending",
                attempt_count=0,
                available_at=datetime.now(UTC),
            )
        )
        queued_keys.add(dedupe_key)
        queued += 1
    return queued


def queue_email(
    db: DbSession,
    kind: str,
    recipients: list[str],
    ctx: dict[str, Any],
    *,
    tenant_id: str | None = None,
    idempotency_key: str | None = None,
) -> int:
    """Render and queue messages in the caller's domain transaction."""
    if not idempotency_key:
        raise ValueError("database-backed email requires a stable idempotency_key")
    targets = _resolve_recipients(filter_recipients_by_preference(db, tenant_id, kind, recipients))
    if not targets:
        return 0
    safe_context = _sanitize_email_context(ctx)
    try:
        subject, html_body, text_body = render(kind, safe_context)
    except Exception:  # noqa: BLE001 - malformed templates must not break the event
        logger.exception("email %s render failed", kind)
        return 0
    return _enqueue_email(
        db,
        tenant_id=tenant_id,
        kind=kind,
        recipients=targets,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        context=safe_context,
        idempotency_key=idempotency_key,
    )


def process_email_outbox_batch(session_factory, settings=None) -> int:
    """Claim and deliver a batch; retries are bounded and provider-idempotent."""
    settings = settings or get_settings()
    if not settings.resend_api_key or not settings.email_from.strip():
        return 0
    from tracewarden_api.services.email_outbox import ResendEmailTransport, process_due_emails

    transport = ResendEmailTransport(settings.resend_api_key)
    return process_due_emails(
        session_factory,
        transport=transport,
        max_attempts=settings.email_outbox_max_attempts,
        batch_size=settings.email_outbox_batch_size,
        sender=settings.email_from,
        reply_to=settings.email_reply_to,
    )


def billing_recipients(db: DbSession, tenant_id: str) -> list[str]:
    """Emails of the tenant's owner and admin members (billing contacts)."""
    from sqlalchemy import select

    from tracewarden_api.models import Membership, Role, User

    rows = db.execute(
        select(User.email)
        .join(Membership, Membership.user_id == User.id)
        .join(Role, Role.id == Membership.role_id)
        .where(
            Membership.tenant_id == tenant_id,
            Membership.status == "active",
            User.is_active.is_(True),
            Role.slug.in_(["owner", "admin"]),
        )
    ).scalars().all()
    return list(rows)


_OWNER_PRIVATE_KEYS = frozenset(
    {"contact_email", "email", "actor_email", "intended_use", "user_id", "api_key", "secret", "password", "token"}
)
_OWNER_EMAIL_PATTERN = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE
)
_OWNER_CREDENTIAL_PATTERN = re.compile(
    r"\b(?:twk_(?:live|test)_|whsec_|sk_(?:live|test)_|re_)[A-Z0-9_-]+\b",
    re.IGNORECASE,
)
_OWNER_INLINE_SECRET_PATTERN = re.compile(
    r"\b(?:api[_ -]?key|password|token|secret)\s*[:=]\s*\S+",
    re.IGNORECASE,
)


def _sanitize_owner_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _sanitize_owner_value(item)
            for key, item in value.items()
            if str(key).casefold() not in _OWNER_PRIVATE_KEYS
        }
    if isinstance(value, list):
        return [_sanitize_owner_value(item) for item in value]
    if isinstance(value, str):
        value = _OWNER_EMAIL_PATTERN.sub("[redacted email]", value)
        value = _OWNER_CREDENTIAL_PATTERN.sub("[redacted credential]", value)
        value = _OWNER_INLINE_SECRET_PATTERN.sub("[redacted credential]", value)
        return value
    return value


def _sanitize_owner_context(ctx: dict[str, Any]) -> dict[str, Any]:
    return _sanitize_owner_value(ctx)


def owner_notify(
    kind_or_db: str | DbSession,
    ctx_or_kind: dict[str, Any] | str,
    payload: dict[str, Any] | None = None,
    *,
    db: DbSession | None = None,
    tenant_id: str | None = None,
    idempotency_key: str | None = None,
) -> int:
    """Queue a redacted platform-owner notice; no-op without an owner address."""
    if isinstance(kind_or_db, DbSession):
        db = kind_or_db
        if not isinstance(ctx_or_kind, str) or payload is None:
            raise TypeError("owner_notify(session, kind, context) requires a kind and context")
        kind = ctx_or_kind
        ctx = payload
    else:
        kind = kind_or_db
        if not isinstance(ctx_or_kind, dict):
            raise TypeError("owner_notify(kind, context) requires an email context")
        ctx = ctx_or_kind

    settings = get_settings()
    target = settings.owner_notify_email.strip()
    if not target:
        logger.debug("owner_notify %s skipped: no owner email configured", kind)
        return 0
    safe_context = _sanitize_owner_context(ctx)
    if db is not None:
        if not idempotency_key:
            raise ValueError("database-backed owner email requires a stable idempotency_key")
        return queue_email(
            db,
            kind,
            [target],
            safe_context,
            tenant_id=tenant_id,
            idempotency_key=idempotency_key,
        )
    send_async(kind, [target], safe_context)
    return 1
