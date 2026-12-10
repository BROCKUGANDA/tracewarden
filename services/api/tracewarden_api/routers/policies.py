"""Security policies for the current tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import Policy
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.traces import PolicyCreate, PolicyOut

router = APIRouter(prefix="/policies", tags=["policies"])


@router.get("", response_model=list[PolicyOut])
def list_policies(
    principal: Principal = Depends(require_scope()), session: Session = Depends(get_db)
) -> list[PolicyOut]:
    rows = session.scalars(
        select(Policy)
        .where(Policy.tenant_id == principal.tenant_id)
        .order_by(Policy.created_at.desc())
    ).all()
    return [PolicyOut.model_validate(r) for r in rows]


@router.post("", response_model=PolicyOut, status_code=201)
def create_policy(
    body: PolicyCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> PolicyOut:
    duplicate = session.scalar(
        select(Policy).where(Policy.tenant_id == principal.tenant_id, Policy.slug == body.slug)
    )
    if duplicate is not None:
        raise ProblemError(409, "policy-exists", "Conflict", detail="Slug already in use.")
    policy = Policy(
        tenant_id=principal.tenant_id,
        name=body.name,
        slug=body.slug,
        description=body.description,
        severity_floor=body.severity_floor,
        rules=body.rules,
    )
    session.add(policy)
    audit(
        session, request, principal, action="policy.create", resource_type="policy",
        resource_id=policy.id, detail={"slug": body.slug},
    )
    session.commit()
    return PolicyOut.model_validate(policy)


@router.delete("/{policy_id}", status_code=204)
def delete_policy(
    policy_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> None:
    policy = session.scalar(
        select(Policy).where(Policy.id == policy_id, Policy.tenant_id == principal.tenant_id)
    )
    if policy is None:
        raise ProblemError(404, "policy-not-found", "Not Found", detail="Unknown policy.")
    session.delete(policy)
    audit(
        session, request, principal, action="policy.delete", resource_type="policy",
        resource_id=policy_id,
    )
    session.commit()
