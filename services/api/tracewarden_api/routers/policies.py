"""Security policies for the current tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import Policy, PolicyVersion
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.traces import (
    PolicyCreate,
    PolicyOut,
    PolicyVersionCreate,
    PolicyVersionOut,
)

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


def _get_policy(session: Session, tenant_id: str, policy_id: str) -> Policy:
    policy = session.scalar(
        select(Policy).where(Policy.id == policy_id, Policy.tenant_id == tenant_id)
    )
    if policy is None:
        raise ProblemError(404, "policy-not-found", "Not Found", detail="Unknown policy.")
    return policy


@router.post("/{policy_id}/versions", response_model=PolicyVersionOut, status_code=201)
def create_policy_version(
    policy_id: str,
    body: PolicyVersionCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> PolicyVersionOut:
    policy = _get_policy(session, principal.tenant_id, policy_id)
    latest = session.scalar(
        select(PolicyVersion)
        .where(PolicyVersion.policy_id == policy.id)
        .order_by(PolicyVersion.version.desc())
    )
    version = PolicyVersion(
        tenant_id=principal.tenant_id,
        policy_id=policy.id,
        version=(latest.version + 1) if latest else 1,
        body=body.body,
        status="draft",
        created_by_user_id=principal.user.id,
    )
    session.add(version)
    audit(
        session, request, principal, action="policy_version.create",
        resource_type="policy_version", resource_id=version.id,
        detail={"policy": policy.slug, "version": version.version},
    )
    session.commit()
    return PolicyVersionOut.model_validate(version)


@router.post("/{policy_id}/versions/{version_number}/publish", response_model=PolicyVersionOut)
def publish_policy_version(
    policy_id: str,
    version_number: int,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> PolicyVersionOut:
    policy = _get_policy(session, principal.tenant_id, policy_id)
    row = session.scalar(
        select(PolicyVersion).where(
            PolicyVersion.policy_id == policy.id,
            PolicyVersion.version == version_number,
            PolicyVersion.tenant_id == principal.tenant_id,
        )
    )
    if row is None:
        raise ProblemError(404, "policy-version-not-found", "Not Found", detail="Unknown policy version.")
    previous = session.scalars(
        select(PolicyVersion).where(
            PolicyVersion.policy_id == policy.id, PolicyVersion.status == "published"
        )
    ).all()
    for old in previous:
        old.status = "approved"
    row.status = "published"
    audit(
        session, request, principal, action="policy_version.publish",
        resource_type="policy_version", resource_id=row.id,
        detail={"policy": policy.slug, "version": row.version},
    )
    session.commit()
    return PolicyVersionOut.model_validate(row)


@router.post("/{policy_id}/rollback", response_model=PolicyVersionOut)
def rollback_policy(
    policy_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> PolicyVersionOut:
    policy = _get_policy(session, principal.tenant_id, policy_id)
    published = session.scalar(
        select(PolicyVersion)
        .where(PolicyVersion.policy_id == policy.id, PolicyVersion.status == "published")
    )
    drafts = session.scalars(
        select(PolicyVersion)
        .where(
            PolicyVersion.policy_id == policy.id,
            PolicyVersion.status.in_(["approved", "published"]),
        )
        .order_by(PolicyVersion.version.desc())
    ).all()
    target = next((d for d in drafts if published is None or d.version < published.version), None)
    if target is None:
        raise ProblemError(409, "policy-rollback-unavailable", "Conflict", detail="No earlier published version.")
    if published is not None:
        published.status = "rolled_back"
    target.status = "published"
    audit(
        session, request, principal, action="policy.rollback",
        resource_type="policy_version", resource_id=target.id,
        detail={"policy": policy.slug, "version": target.version},
    )
    session.commit()
    return PolicyVersionOut.model_validate(target)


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
