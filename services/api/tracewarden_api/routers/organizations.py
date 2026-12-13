"""Organization profile and membership management."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import Membership, Role, User
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.tenancy import (
    MemberInvite,
    MemberOut,
    MemberRoleUpdate,
    OrganizationOut,
    OrganizationUpdate,
    RoleOut,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


def _member_out(membership: Membership, user: User, role: Role) -> MemberOut:
    return MemberOut(
        id=membership.id,
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=role.slug,
        status=membership.status,
        created_at=membership.created_at,
    )


@router.get("/current", response_model=OrganizationOut)
def get_current_org(principal: Principal = Depends(require_scope())) -> OrganizationOut:
    return OrganizationOut.model_validate(principal.org)


@router.patch("/current", response_model=OrganizationOut)
def update_current_org(
    body: OrganizationUpdate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> OrganizationOut:
    org = principal.org
    if body.name is not None:
        org.name = body.name
    audit(
        session, request, principal, action="organization.update", resource_type="organization",
        resource_id=org.id,
    )
    session.commit()
    return OrganizationOut.model_validate(org)


@router.get("/current/members", response_model=list[MemberOut])
def list_members(
    principal: Principal = Depends(require_scope()), session: Session = Depends(get_db)
) -> list[MemberOut]:
    rows = session.execute(
        select(Membership, User, Role)
        .join(User, User.id == Membership.user_id)
        .join(Role, Role.id == Membership.role_id)
        .where(Membership.tenant_id == principal.tenant_id)
        .order_by(Membership.created_at)
    ).all()
    return [_member_out(m, u, r) for m, u, r in rows]


@router.post("/current/members", response_model=MemberOut, status_code=201)
def invite_member(
    body: MemberInvite,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> MemberOut:
    role = session.scalar(select(Role).where(Role.slug == body.role))
    if role is None:
        raise ProblemError(422, "unknown-role", "Invalid role", detail=body.role)
    # Same escalation guard as update_member_role: an admin must not mint an
    # owner (which would outrank the inviter).
    if role.slug == "owner" and principal.role_slug != "owner":
        raise ProblemError(403, "insufficient-role", "Forbidden", detail="Only owners grant owner.")
    user = session.scalar(select(User).where(User.email == body.email))
    if user is None:
        user = User(email=body.email, display_name=body.display_name)
        session.add(user)
        session.flush()
    existing = session.scalar(
        select(Membership).where(
            Membership.tenant_id == principal.tenant_id, Membership.user_id == user.id
        )
    )
    if existing is not None:
        raise ProblemError(409, "member-exists", "Conflict", detail="User is already a member.")
    membership = Membership(
        tenant_id=principal.tenant_id, user_id=user.id, role_id=role.id, status="active"
    )
    session.add(membership)
    session.flush()
    audit(
        session, request, principal, action="membership.invite", resource_type="membership",
        resource_id=membership.id, detail={"email": user.email, "role": role.slug},
    )
    from tracewarden_api.services import email as email_service

    invite_ctx = {
        "organization_name": principal.org.name,
        "role": role.slug,
        "actor_email": principal.user.email,
    }
    email_service.send_async(
        "member_invited",
        [user.email],
        invite_ctx,
        db=session,
        tenant_id=principal.tenant_id,
        idempotency_key=f"membership-invited:{membership.id}:member",
    )
    email_service.owner_notify(
        "member_invited",
        invite_ctx,
        db=session,
        tenant_id=principal.tenant_id,
        idempotency_key=f"membership-invited:{membership.id}:owner",
    )
    session.commit()
    return _member_out(membership, user, role)


@router.patch("/current/members/{membership_id}", response_model=MemberOut)
def update_member_role(
    membership_id: str,
    body: MemberRoleUpdate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> MemberOut:
    membership = session.scalar(
        select(Membership).where(
            Membership.id == membership_id, Membership.tenant_id == principal.tenant_id
        )
    )
    if membership is None:
        raise ProblemError(404, "member-not-found", "Not Found", detail="Unknown member.")
    current_role = session.get(Role, membership.role_id)
    if body.role == "owner" and principal.role_slug != "owner":
        raise ProblemError(403, "insufficient-role", "Forbidden", detail="Only owners grant owner.")
    if current_role is not None and current_role.slug == "owner" and principal.role_slug != "owner":
        raise ProblemError(403, "insufficient-role", "Forbidden", detail="Cannot change an owner.")
    role = session.scalar(select(Role).where(Role.slug == body.role))
    if role is None:
        raise ProblemError(422, "unknown-role", "Invalid role", detail=body.role)
    membership.role_id = role.id
    user = session.get(User, membership.user_id)
    audit(
        session, request, principal, action="membership.role_update", resource_type="membership",
        resource_id=membership.id, detail={"role": role.slug},
    )
    session.commit()
    return _member_out(membership, user, role)  # type: ignore[arg-type]


@router.delete("/current/members/{membership_id}", status_code=204)
def remove_member(
    membership_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> None:
    membership = session.scalar(
        select(Membership).where(
            Membership.id == membership_id, Membership.tenant_id == principal.tenant_id
        )
    )
    if membership is None:
        raise ProblemError(404, "member-not-found", "Not Found", detail="Unknown member.")
    role = session.get(Role, membership.role_id)
    if role is not None and role.slug == "owner":
        raise ProblemError(409, "owner-immutable", "Conflict", detail="Owners cannot be removed.")
    session.delete(membership)
    audit(
        session, request, principal, action="membership.remove", resource_type="membership",
        resource_id=membership_id,
    )
    session.commit()


@router.get("/current/roles", response_model=list[RoleOut])
def list_roles(
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> list[RoleOut]:
    """The fixed role catalog with this tenant's membership count per role."""
    counts = dict(
        session.execute(
            select(Membership.role_id, func.count())
            .where(Membership.tenant_id == principal.tenant_id)
            .group_by(Membership.role_id)
        ).all()
    )
    roles = session.scalars(select(Role).order_by(Role.rank)).all()
    return [
        RoleOut(
            slug=role.slug,
            name=role.name,
            description=role.description,
            rank=role.rank,
            members=counts.get(role.id, 0),
        )
        for role in roles
    ]
