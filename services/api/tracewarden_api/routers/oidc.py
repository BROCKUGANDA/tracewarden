"""OIDC SSO endpoints: discovery, authorize URL, and code exchange.

Active only when the issuer/client are configured (see
``services/oidc.py``); otherwise every endpoint refuses with 503
``oidc-not-configured`` instead of fabricating an identity flow. A
successful exchange returns the verified identity claims and the user's
existing tenant memberships. It mints no API credential and sets no
session — the web tier owns session establishment, so a callback response
is not a bearer credential.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.config import Settings
from tracewarden_api.deps import get_db, get_settings_dep
from tracewarden_api.models import Membership, Role, User
from tracewarden_api.services import oidc as oidc_service

router = APIRouter(prefix="/auth/oidc", tags=["auth"])


class AuthorizeUrlOut(BaseModel):
    configured: bool
    url: str | None = None


class ExchangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=4096)
    redirect_uri: str = Field(min_length=1, max_length=2048)
    code_verifier: str | None = Field(default=None, max_length=256)


class MembershipOut(BaseModel):
    tenant_id: str
    role: str


class ExchangeOut(BaseModel):
    subject: str
    email: str | None
    name: str | None
    user_id: str | None
    memberships: list[MembershipOut]


@router.get("/configured", response_model=AuthorizeUrlOut)
def oidc_configured(settings: Settings = Depends(get_settings_dep)) -> AuthorizeUrlOut:
    return AuthorizeUrlOut(configured=oidc_service.oidc_configured(settings))


@router.get("/authorize-url", response_model=AuthorizeUrlOut)
def authorize_url(
    redirect_uri: str,
    state: str = Query(min_length=16, max_length=256),
    code_challenge: str | None = None,
    settings: Settings = Depends(get_settings_dep),
) -> AuthorizeUrlOut:
    discovery = oidc_service.fetch_discovery(settings)
    url = oidc_service.build_authorize_url(
        settings, discovery, redirect_uri=redirect_uri, state=state,
        code_challenge=code_challenge,
    )
    return AuthorizeUrlOut(configured=True, url=url)


@router.post("/exchange", response_model=ExchangeOut)
def exchange(
    body: ExchangeRequest,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> ExchangeOut:
    discovery = oidc_service.fetch_discovery(settings)
    id_token = oidc_service.exchange_code(
        settings, discovery, code=body.code, redirect_uri=body.redirect_uri,
        code_verifier=body.code_verifier,
    )
    claims: dict[str, Any] = oidc_service.verify_id_token(settings, discovery, id_token)

    email = claims.get("email") if isinstance(claims.get("email"), str) else None
    user = (
        session.scalar(select(User).where(User.email == email)) if email else None
    )
    memberships: list[MembershipOut] = []
    if user is not None:
        rows = (
            session.execute(
                select(Membership.tenant_id, Role.slug)
                .join(Role, Role.id == Membership.role_id)
                .where(Membership.user_id == user.id, Membership.status == "active")
            )
            .all()
        )
        memberships = [MembershipOut(tenant_id=tid, role=slug) for tid, slug in rows]

    return ExchangeOut(
        subject=str(claims["sub"]),
        email=email,
        name=claims.get("name") if isinstance(claims.get("name"), str) else None,
        user_id=user.id if user is not None else None,
        memberships=memberships,
    )
