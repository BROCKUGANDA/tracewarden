"""API credential lifecycle for the current tenant."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.config import Settings
from tracewarden_api.deps import (
    Principal,
    get_db,
    get_settings_dep,
    require_scope,
    require_role,
)
from tracewarden_api.models import ApiCredential
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.tenancy import (
    ApiCredentialCreate,
    ApiCredentialCreated,
    ApiCredentialOut,
)
from tracewarden_api.security import generate_api_key, hash_api_key, key_prefix

router = APIRouter(prefix="/api-credentials", tags=["api-credentials"])


@router.get("", response_model=list[ApiCredentialOut])
def list_credentials(
    principal: Principal = Depends(require_scope()), session: Session = Depends(get_db)
) -> list[ApiCredentialOut]:
    rows = session.scalars(
        select(ApiCredential)
        .where(ApiCredential.tenant_id == principal.tenant_id)
        .order_by(ApiCredential.created_at.desc())
    ).all()
    return [ApiCredentialOut.model_validate(r) for r in rows]


@router.post("", response_model=ApiCredentialCreated, status_code=201)
def create_credential(
    body: ApiCredentialCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> ApiCredentialCreated:
    if principal.scopes and "*" not in principal.scopes:
        excess_scopes = sorted(set(body.scopes) - set(principal.scopes))
        if excess_scopes:
            raise ProblemError(
                403,
                "scope-escalation-forbidden",
                "Forbidden",
                detail="A credential cannot grant scopes its creator does not hold.",
                extra={"excess_scopes": excess_scopes},
            )

    raw_key = generate_api_key()
    credential = ApiCredential(
        tenant_id=principal.tenant_id,
        user_id=principal.user.id,
        name=body.name,
        prefix=key_prefix(raw_key, settings.api_key_prefix_length),
        hashed_key=hash_api_key(raw_key),
        scopes=list(body.scopes),
        expires_at=body.expires_at,
    )
    session.add(credential)
    session.flush()
    audit(
        session, request, principal, action="api_credential.create", resource_type="api_credential",
        resource_id=credential.id,
        detail={"name": body.name, "scopes": list(body.scopes)},
    )
    # Security notice and credential creation share one transaction; the key
    # itself is never included in the outbox payload.
    from tracewarden_api.services import email as email_service

    recipients = email_service.billing_recipients(session, principal.tenant_id)
    email_service.send_async(
        "credential_created",
        recipients,
        {
            "name": body.name,
            "prefix": credential.prefix,
            "scopes": list(body.scopes),
            "expires_at": body.expires_at.isoformat() if body.expires_at else "never",
            "organization_name": principal.org.name,
            "actor_email": principal.user.email,
        },
        db=session,
        tenant_id=principal.tenant_id,
        idempotency_key=f"credential-created:{credential.id}:member",
    )
    email_service.owner_notify(
        "credential_created",
        {
            "name": body.name,
            "prefix": credential.prefix,
            "scopes": list(body.scopes),
            "expires_at": body.expires_at.isoformat() if body.expires_at else "never",
            "organization_name": principal.org.name,
            "actor_email": principal.user.email,
        },
        db=session,
        tenant_id=principal.tenant_id,
        idempotency_key=f"credential-created:{credential.id}:owner",
    )
    session.commit()
    base = ApiCredentialOut.model_validate(credential)
    return ApiCredentialCreated(**base.model_dump(), api_key=raw_key)


@router.post("/{credential_id}/revoke", response_model=ApiCredentialOut)
def revoke_credential(
    credential_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> ApiCredentialOut:
    credential = session.scalar(
        select(ApiCredential).where(
            ApiCredential.id == credential_id, ApiCredential.tenant_id == principal.tenant_id
        )
    )
    if credential is None:
        raise ProblemError(404, "credential-not-found", "Not Found", detail="Unknown credential.")
    if credential.revoked_at is None:
        credential.revoked_at = datetime.now(UTC)
    audit(
        session, request, principal, action="api_credential.revoke", resource_type="api_credential",
        resource_id=credential.id,
    )
    # Security notice to owners/admins + the platform owner.
    from tracewarden_api.services import email as email_service

    ctx = {
        "name": credential.name,
        "prefix": credential.prefix,
        "revoked_at": credential.revoked_at.strftime("%d %b %Y %H:%M UTC")
        if credential.revoked_at
        else "",
        "organization_name": principal.org.name,
        "actor_email": principal.user.email,
    }
    recipients = email_service.billing_recipients(session, principal.tenant_id)
    revoke_key = f"credential-revoked:{credential.id}:{credential.revoked_at.isoformat()}"
    email_service.send_async(
        "credential_revoked",
        recipients,
        ctx,
        db=session,
        tenant_id=principal.tenant_id,
        idempotency_key=f"{revoke_key}:member",
    )
    email_service.owner_notify(
        "credential_revoked",
        ctx,
        db=session,
        tenant_id=principal.tenant_id,
        idempotency_key=f"{revoke_key}:owner",
    )
    session.commit()
    return ApiCredentialOut.model_validate(credential)
