"""Webhook subscriptions for the current tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import WebhookSubscription
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.traces import WebhookCreate, WebhookOut

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.get("", response_model=list[WebhookOut])
def list_webhooks(
    principal: Principal = Depends(require_scope()), session: Session = Depends(get_db)
) -> list[WebhookOut]:
    rows = session.scalars(
        select(WebhookSubscription)
        .where(WebhookSubscription.tenant_id == principal.tenant_id)
        .order_by(WebhookSubscription.created_at.desc())
    ).all()
    return [WebhookOut.model_validate(r) for r in rows]


@router.post(
    "",
    response_model=WebhookOut,
    status_code=201,
    deprecated=True,
    description=(
        "Deprecated, stored-only subscriptions. This route does not deliver outbound "
        "requests, and signed delivery management is not currently exposed as an API."
    ),
)
def create_webhook(
    body: WebhookCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> WebhookOut:
    subscription = WebhookSubscription(
        tenant_id=principal.tenant_id,
        url=body.url,
        events=sorted(set(body.events)),
        description=body.description,
    )
    session.add(subscription)
    audit(
        session, request, principal, action="webhook.create", resource_type="webhook",
        resource_id=subscription.id, detail={"events": subscription.events},
    )
    session.commit()
    return WebhookOut.model_validate(subscription)


@router.delete("/{webhook_id}", status_code=204)
def delete_webhook(
    webhook_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> None:
    subscription = session.scalar(
        select(WebhookSubscription).where(
            WebhookSubscription.id == webhook_id,
            WebhookSubscription.tenant_id == principal.tenant_id,
        )
    )
    if subscription is None:
        raise ProblemError(404, "webhook-not-found", "Not Found", detail="Unknown webhook.")
    session.delete(subscription)
    audit(
        session, request, principal, action="webhook.delete", resource_type="webhook",
        resource_id=webhook_id,
    )
    session.commit()
