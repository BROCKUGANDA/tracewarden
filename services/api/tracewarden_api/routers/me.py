"""Who am I: the caller's tenant, user and role for the current API key.

The web dashboard uses this to gate privileged pages on the key's real role
rather than a client-side preference.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from tracewarden_api.deps import Principal, require_scope

router = APIRouter(prefix="/me", tags=["me"])


class MeOut(BaseModel):
    tenant_id: str
    organization_slug: str
    organization_name: str
    user_id: str
    user_email: str
    role: str
    scopes: list[str]


@router.get("", response_model=MeOut, summary="Current credential's identity and role")
def me(principal: Principal = Depends(require_scope())) -> MeOut:
    return MeOut(
        tenant_id=principal.tenant_id,
        organization_slug=principal.org.slug,
        organization_name=principal.org.name,
        user_id=principal.user.id,
        user_email=principal.user.email,
        role=principal.role_slug,
        scopes=list(principal.scopes),
    )
