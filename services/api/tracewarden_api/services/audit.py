"""Append-only audit logging for security-relevant actions."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from tracewarden_api.models import AuditRecord
from tracewarden_api.models.base import utcnow


def record_audit(
    session: Session,
    *,
    tenant_id: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_user_id: str | None = None,
    actor_credential_id: str | None = None,
    outcome: str = "success",
    request_id: str | None = None,
    ip_address: str | None = None,
    detail: dict[str, Any] | None = None,
) -> AuditRecord:
    """Stage an audit record on the session; the caller commits it with its work."""
    record = AuditRecord(
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        actor_credential_id=actor_credential_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        request_id=request_id,
        ip_address=ip_address,
        detail=detail or {},
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(record)
    return record
