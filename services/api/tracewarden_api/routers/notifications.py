"""Tenant-scoped transactional email preferences."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_scope
from tracewarden_api.models import NotificationPreference
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit

router = APIRouter(prefix="/notifications", tags=["notifications"])

EVENTS = (
    ("security", "Security alerts", "Account security and access-protection events.", True),
    ("billing", "Billing and subscriptions", "Invoices, payment changes, and subscription status.", True),
    ("account_access", "Account access", "Membership invitations and workspace access changes.", False),
    ("trace_reports", "Trace and report activity", "When an analysis or requested report completes.", False),
    ("subnet_operations", "Subnet operations", "Confirmed subnet registration, emission, and weight outcomes.", False),
    ("market_updates", "Market status updates", "Verified Alpha and SAMU market-status changes.", False),
    ("weekly_digest", "Weekly digest", "A summary of security and workspace activity.", False),
)
EVENTS_BY_TYPE = {event[0]: event for event in EVENTS}


class NotificationPreferenceOut(BaseModel):
    event_type: str
    label: str
    description: str
    email_enabled: bool
    mandatory: bool


class NotificationPreferencesOut(BaseModel):
    recipient_email: str
    items: list[NotificationPreferenceOut]


class NotificationPreferenceUpdate(BaseModel):
    email_enabled: bool


def _preference_out(event_type: str, enabled: bool) -> NotificationPreferenceOut:
    _event_type, label, description, mandatory = EVENTS_BY_TYPE[event_type]
    return NotificationPreferenceOut(
        event_type=event_type,
        label=label,
        description=description,
        email_enabled=enabled or mandatory,
        mandatory=mandatory,
    )


@router.get("/preferences", response_model=NotificationPreferencesOut)
def get_notification_preferences(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> NotificationPreferencesOut:
    rows = session.scalars(
        select(NotificationPreference).where(
            NotificationPreference.tenant_id == principal.tenant_id,
            NotificationPreference.user_id == principal.user.id,
        )
    ).all()
    configured = {row.event_type: row.email_enabled for row in rows}
    return NotificationPreferencesOut(
        recipient_email=principal.user.email,
        items=[
            _preference_out(event_type, configured.get(event_type, True))
            for event_type, _label, _description, _mandatory in EVENTS
        ],
    )


@router.put("/preferences/{event_type}", response_model=NotificationPreferenceOut)
def update_notification_preference(
    event_type: str,
    body: NotificationPreferenceUpdate,
    request: Request,
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> NotificationPreferenceOut:
    if event_type not in EVENTS_BY_TYPE:
        raise ProblemError(404, "notification-event-not-found", "Not Found", detail="Unknown notification event.")
    if EVENTS_BY_TYPE[event_type][3] and not body.email_enabled:
        raise ProblemError(
            422,
            "mandatory-notification",
            "Unprocessable Entity",
            detail="Security and billing notifications cannot be disabled.",
        )

    preference = session.scalar(
        select(NotificationPreference).where(
            NotificationPreference.tenant_id == principal.tenant_id,
            NotificationPreference.user_id == principal.user.id,
            NotificationPreference.event_type == event_type,
        )
    )
    if preference is None:
        preference = NotificationPreference(
            tenant_id=principal.tenant_id,
            user_id=principal.user.id,
            event_type=event_type,
            email_enabled=body.email_enabled,
        )
        session.add(preference)
    else:
        preference.email_enabled = body.email_enabled

    audit(
        session,
        request,
        principal,
        action="notification_preference.update",
        resource_type="notification_preference",
        resource_id=preference.id,
        detail={"event_type": event_type, "email_enabled": body.email_enabled},
    )
    session.commit()
    return _preference_out(event_type, body.email_enabled)