"""Shared router helpers: pagination and audit context."""

from __future__ import annotations

from typing import Any, TypeVar

from fastapi import Request
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal
from tracewarden_api.schemas.common import Page
from tracewarden_api.services.audit import record_audit

M = TypeVar("M")


def paginate(
    session: Session,
    stmt: Select,
    *,
    limit: int,
    offset: int,
    schema: Any,
    mapper: Any = None,
) -> Page:
    """Page a query. ``mapper`` converts a row to the schema; default is model_validate."""
    total = session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = session.scalars(stmt.limit(limit).offset(offset)).all()
    convert = mapper or schema.model_validate
    return Page(
        items=[convert(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def client_ip(request: Request) -> str | None:
    if request.client is None:
        return None
    return request.client.host


def audit(
    session: Session,
    request: Request,
    principal: Principal,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    record_audit(
        session,
        tenant_id=principal.tenant_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_user_id=principal.user.id,
        actor_credential_id=principal.credential_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=client_ip(request),
        detail=detail,
    )
