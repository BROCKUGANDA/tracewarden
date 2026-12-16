"""Inbox notification emission (idempotent by dedupe_key)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.models import NotificationRead, NotificationRecord


def notify(
    session: Session,
    tenant_id: str,
    *,
    kind: str,
    title: str,
    body: str = "",
    user_id: str | None = None,
    dedupe_key: str | None = None,
) -> NotificationRecord | None:
    """Insert a notification unless one with the same dedupe_key exists."""
    if dedupe_key is not None:
        existing = session.scalar(
            select(NotificationRecord).where(
                NotificationRecord.tenant_id == tenant_id,
                NotificationRecord.dedupe_key == dedupe_key,
            )
        )
        if existing is not None:
            return None
    record = NotificationRecord(
        tenant_id=tenant_id,
        user_id=user_id,
        kind=kind,
        title=title,
        body=body,
        dedupe_key=dedupe_key,
    )
    session.add(record)
    session.flush()
    return record


def visible_notifications_query(session: Session, tenant_id: str, user_id: str):
    """Broadcast (user_id NULL) plus the caller's own notifications."""
    from sqlalchemy import or_

    return select(NotificationRecord).where(
        NotificationRecord.tenant_id == tenant_id,
        or_(
            NotificationRecord.user_id.is_(None),
            NotificationRecord.user_id == user_id,
        ),
    )


def mark_read(
    session: Session, tenant_id: str, user_id: str, notification_id: str
) -> NotificationRead:
    existing = session.scalar(
        select(NotificationRead).where(
            NotificationRead.notification_id == notification_id,
            NotificationRead.user_id == user_id,
        )
    )
    if existing is not None:
        return existing
    receipt = NotificationRead(
        tenant_id=tenant_id,
        notification_id=notification_id,
        user_id=user_id,
        read_at=datetime.now(UTC),
    )
    session.add(receipt)
    session.flush()
    return receipt
