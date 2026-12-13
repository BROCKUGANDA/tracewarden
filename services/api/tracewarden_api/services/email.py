"""Branded transactional email (Resend).

OBSIDIAN SIGNAL email templates matching the product theme: obsidian
background, elevated card, signal-cyan accents, JetBrains-style mono for
identifiers. All templates render table-based HTML with inline styles
(email clients strip <style>), plus a plain-text alternative.

Sending is fire-and-forget from a worker thread: an email outage must never
fail the API request that triggered it. With TRACEWARDEN_RESEND_API_KEY unset
(or a send failure) the event is logged and dropped — the source of truth
remains the database and audit log, not the mailbox.
"""

from __future__ import annotations

import html
import logging
import threading
from typing import Any

import httpx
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
    return f"""\
<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:{BG};">
<div style="display:none;max-height:0;overflow:hidden;">{title}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{BG};padding:32px 12px;">
<tr><td align="center">
  <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;">
    <tr><td style="padding:0 4px 18px 4px;">
      <span style="font-family:'Space Grotesk',Arial,sans-serif;font-size:16px;font-weight:700;letter-spacing:0.16em;color:{TEXT};">SAMURAI</span>
      <span style="font-family:Arial,sans-serif;font-size:11px;color:{CYAN};letter-spacing:0.08em;">&#9679; TRACE&#8202;WARDEN SIGNAL</span>
    </td></tr>
    <tr><td style="background:{CARD};border:1px solid {BORDER};border-radius:14px;padding:32px;">
      <h1 style="margin:0 0 16px 0;font-family:'Space Grotesk',Arial,sans-serif;font-size:21px;line-height:1.3;font-weight:600;color:{TEXT};">{_esc(title)}</h1>
      {body_html}
    </td></tr>
    <tr><td style="padding:18px 4px 0 4px;">
      <p style="margin:0;font-family:Arial,sans-serif;font-size:11.5px;line-height:1.6;color:{MUTED};">{footer_note}</p>
      <p style="margin:6px 0 0 0;font-family:Arial,sans-serif;font-size:11.5px;color:{MUTED};">
        <a href="https://tracewarden.aiazimara.com" style="color:{CYAN};text-decoration:none;">tracewarden.aiazimara.com</a>
        &#183; SAMURAI subnet on Bittensor
      </p>
      <p style="margin:8px 0 0 0;font-family:Arial,sans-serif;font-size:11.5px;color:{MUTED};">
        <a href="https://tracewarden.aiazimara.com/developers/documentation" style="color:{CYAN};text-decoration:none;">API docs</a>
        &#183; <a href="https://tracewarden.aiazimara.com/billing" style="color:{CYAN};text-decoration:none;">Billing</a>
        &#183; <a href="https://tracewarden.aiazimara.com/developers/api-keys" style="color:{CYAN};text-decoration:none;">API keys</a>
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
    product_url = "https://tracewarden.aiazimara.com"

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
        footer = "You requested this from tracewarden.aiazimara.com. If it wasn't you, ignore this email."
        return title, _layout(title, body, footer), text

    if kind == "welcome_provisioned":
        # To the new owner: their workspace exists; here is the credential.
        title = f"Your TRACEWARDEN workspace is ready — {ctx.get('organization_name', '')}"
        body = (
            _paragraph(f"Welcome aboard. Your <strong style=\"color:{TEXT};\">{_esc(ctx.get('plan_name', 'Developer'))}</strong> workspace is provisioned and your owner API credential is below.")
            + f"<div style=\"background:{CARD_2};border:1px solid {BORDER};border-radius:10px;padding:16px 18px;margin:0 0 18px 0;\">"
            + f"<p style=\"margin:0 0 8px 0;font-family:Arial,sans-serif;font-size:11px;letter-spacing:0.1em;color:{MUTED};\">OWNER API CREDENTIAL — SHOWN ONCE</p>"
            + f"<p style=\"margin:0;font-family:'JetBrains Mono',Consolas,monospace;font-size:13px;color:{CYAN};word-break:break-all;\">{_esc(ctx.get('api_key', ''))}</p></div>"
            + _kv_table(
                [
                    ("Organization", ctx.get("organization_name", "")),
                    ("Plan", ctx.get("plan_name", "")),
                    ("Role", "owner"),
                ],
                mono_keys=False,
            )
            + _paragraph(f"Use it as <span style=\"font-family:'JetBrains Mono',Consolas,monospace;font-size:12px;color:{TEXT};\">Authorization: Bearer …</span> against the TRACEWARDEN API, or paste it at sign-in.")
            + _button(f"{product_url}/login", "Sign in to your workspace")
        )
        text = (
            f"Your TRACEWARDEN workspace is ready: {ctx.get('organization_name', '')}\n\n"
            f"Owner API credential (shown once):\n{ctx.get('api_key', '')}\n\n"
            f"Sign in: {product_url}/login\n"
            f"Docs: {product_url}/developers/documentation\n"
            "Store this credential now — it cannot be recovered, only re-issued."
        )
        footer = "This email carries a live credential: store it in a secret manager and rotate it after first sign-in if it may have been forwarded."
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


def send_async(kind: str, recipients: list[str], ctx: dict[str, Any]) -> None:
    """Render and send on a worker thread; never raises, never blocks.

    Disabled (no API key) and failure paths log at warning level and return.
    """
    settings = get_settings()
    if not settings.resend_api_key:
        logger.debug("email %s skipped: RESEND_API_KEY not configured", kind)
        return
    targets = _resolve_recipients(recipients)
    if not targets:
        logger.debug("email %s skipped: no recipients", kind)
        return

    try:
        subject, html_body, text_body = render(kind, ctx)
    except Exception:  # noqa: BLE001 — template bugs must not break callers
        logger.exception("email %s render failed", kind)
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
    # Every user-facing event is also copied to the platform owner (client
    # copy), so both sides see the same message. Skipped when the copy address
    # is already a recipient, and never duplicated in the To header.
    copy = getattr(settings, "email_always_copy", "").strip()
    if copy and copy.casefold() not in {t.casefold() for t in targets}:
        payload["bcc"] = [copy]
    headers = {"Authorization": f"Bearer {settings.resend_api_key}"}

    def _deliver() -> None:
        try:
            with httpx.Client(timeout=10) as client:
                res = client.post(RESEND_API_URL, json=payload, headers=headers)
            if res.status_code >= 400:
                logger.warning("email %s send failed: %s %s", kind, res.status_code, res.text[:200])
        except Exception:  # noqa: BLE001
            logger.exception("email %s send error", kind)

    threading.Thread(target=_deliver, name=f"email-{kind}", daemon=True).start()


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


def owner_notify(kind: str, ctx: dict[str, Any]) -> None:
    """Send a platform-owner notification (access requests, provisioning,
    security events). No-op when TRACEWARDEN_OWNER_NOTIFY_EMAIL is unset."""
    settings = get_settings()
    target = settings.owner_notify_email.strip()
    if not target:
        logger.debug("owner_notify %s skipped: no owner email configured", kind)
        return
    send_async(kind, [target], ctx)
