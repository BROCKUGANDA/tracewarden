"""Self-serve workspace access requests.

POST /api/v1/access-requests            public: submit a request
GET  /api/v1/access-requests            owner-only: list (X-Provision-Token)
POST /api/v1/access-requests/{id}/provision
                                        owner-only: approve + provision

Provisioning creates the organization, the owner user, the owner membership
and the owner API credential. The bootstrap credential is returned once in
the token-protected HTTPS response, never in email. The endpoints are guarded
by a shared provisioning token (TRACEWARDEN_PROVISION_TOKEN) rather
than a tenant API key: the requester has no workspace yet, and the platform
owner is a person, not a tenant. When the token is unset provisioning is
disabled (503) — the safe default.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.config import Settings
from tracewarden_api.deps import get_db, get_settings_dep
from tracewarden_api.models import (
    AccessRequest,
    ApiCredential,
    Membership,
    Organization,
    Role,
    User,
)
from tracewarden_api.problems import ProblemError
from tracewarden_api.security import generate_api_key, hash_api_key, key_prefix
from tracewarden_api.services import email as email_service

router = APIRouter(prefix="/access-requests", tags=["access-requests"])

# In-process anti-spam: one pending request per contact email, and a
# per-email cooldown. (The platform is early-stage; a Redis-backed limiter
# replaces this when request volume justifies it.)
_COOLDOWN_SECONDS = 600
_MAX_USE_LEN = 4000


class AccessRequestIn(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    contact_email: EmailStr
    intended_use: str = Field(min_length=8, max_length=_MAX_USE_LEN)


class AccessRequestOut(BaseModel):
    id: str
    organization_name: str
    contact_email: str
    intended_use: str
    status: str
    provisioned_tenant_id: str | None
    decision_note: str
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, row: AccessRequest) -> "AccessRequestOut":
        return cls(
            id=row.id,
            organization_name=row.organization_name,
            contact_email=row.contact_email,
            intended_use=row.intended_use,
            status=row.status,
            provisioned_tenant_id=row.provisioned_tenant_id,
            decision_note=row.decision_note,
            decided_at=row.decided_at,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )


class AccessRequestCreated(AccessRequestOut):
    pass


class ProvisionOut(BaseModel):
    request: AccessRequestOut
    tenant_id: str
    credential_prefix: str
    bootstrap_api_key: str = Field(repr=False)
    welcome_email_queued: bool


def _require_provision_token(
    settings: Settings,
    x_provision_token: str | None,
) -> None:
    if not settings.provision_token:
        raise ProblemError(
            503,
            "provisioning-disabled",
            "Service Unavailable",
            detail="Provisioning is not configured on this deployment.",
        )
    if not x_provision_token or not secrets.compare_digest(
        x_provision_token, settings.provision_token
    ):
        raise ProblemError(
            403,
            "invalid-provision-token",
            "Forbidden",
            detail="Invalid provisioning token.",
        )


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; normalize for arithmetic."""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


@router.post("", response_model=AccessRequestCreated, status_code=201)
def submit_access_request(
    body: AccessRequestIn,
    settings: Settings = Depends(get_settings_dep),
    session: Session = Depends(get_db),
) -> AccessRequestOut:
    email = body.contact_email.lower().strip()
    now = _now()

    existing = session.scalar(
        select(AccessRequest).where(AccessRequest.contact_email == email)
    )
    if existing is not None:
        if existing.status == "pending":
            # Rate-limit repeated submissions without leaking whether the
            # first request was acted on.
            if (now - (_aware(existing.created_at) or now)).total_seconds() < _COOLDOWN_SECONDS:
                raise ProblemError(
                    429,
                    "request-throttled",
                    "Too Many Requests",
                    detail="A request from this email was just received. Please wait before submitting again.",
                )
            # Cooldown elapsed but still pending: refresh intended use, no
            # duplicate row.
            existing.intended_use = body.intended_use
            existing.organization_name = body.organization_name
            row = existing
        else:
            # A decided request exists: allow a fresh request from the same
            # address (e.g. a new organization), as its own record.
            row = AccessRequest(
                organization_name=body.organization_name.strip(),
                contact_email=email,
                intended_use=body.intended_use.strip(),
                status="pending",
            )
            session.add(row)
    else:
        row = AccessRequest(
            organization_name=body.organization_name.strip(),
            contact_email=email,
            intended_use=body.intended_use.strip(),
            status="pending",
        )
        session.add(row)

    session.flush()
    # Keep both notifications in the access-request transaction.
    email_service.owner_notify(
        "access_request_received",
        {
            "organization_name": row.organization_name,
            "contact_email": row.contact_email,
            "intended_use": row.intended_use,
            "created_at": row.created_at.strftime("%d %b %Y %H:%M UTC"),
        },
        db=session,
        idempotency_key=f"access-request:{row.id}:owner",
    )
    email_service.send_async(
        "access_request_confirmation",
        [row.contact_email],
        {"organization_name": row.organization_name, "contact_email": row.contact_email},
        db=session,
        idempotency_key=f"access-request:{row.id}:confirmation",
    )
    session.commit()
    return AccessRequestOut.of(row)


@router.get("", response_model=list[AccessRequestOut])
def list_access_requests(
    status: str | None = None,
    x_provision_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings_dep),
    session: Session = Depends(get_db),
) -> list[AccessRequestOut]:
    _require_provision_token(settings, x_provision_token)
    stmt = select(AccessRequest).order_by(AccessRequest.created_at.desc()).limit(200)
    if status:
        stmt = stmt.where(AccessRequest.status == status)
    rows = session.scalars(stmt).all()
    return [AccessRequestOut.of(r) for r in rows]


@router.post("/{request_id}/provision", response_model=ProvisionOut)
def provision_access_request(
    request_id: str,
    http_request: Request,
    response: Response,
    x_provision_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings_dep),
    session: Session = Depends(get_db),
) -> ProvisionOut:
    _require_provision_token(settings, x_provision_token)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    row = session.get(AccessRequest, request_id)
    if row is None:
        raise ProblemError(404, "unknown-request", "Not Found", detail="No such access request.")
    if row.status != "pending":
        raise ProblemError(
            409,
            "request-already-decided",
            "Conflict",
            detail=f"Request is already {row.status}.",
        )

    now = _now()
    org = Organization(
        name=row.organization_name,
        slug=_unique_slug(session, row.organization_name),
    )
    owner_user = User(email=row.contact_email, display_name="")
    session.add_all([org, owner_user])
    session.flush()

    owner_role = session.scalar(select(Role).where(Role.slug == "owner"))
    assert owner_role is not None  # fixed catalog, bootstrapped at startup
    session.add(
        Membership(tenant_id=org.id, user_id=owner_user.id, role_id=owner_role.id)
    )

    raw_key = generate_api_key()
    credential = ApiCredential(
        tenant_id=org.id,
        user_id=owner_user.id,
        name="owner",
        prefix=key_prefix(raw_key, settings.api_key_prefix_length),
        hashed_key=hash_api_key(raw_key),
        scopes=["*"],
    )
    session.add(credential)

    row.status = "approved"
    row.provisioned_tenant_id = org.id
    row.decided_at = now
    row.decision_note = "provisioned via API"

    from tracewarden_api.services.audit import record_audit

    record_audit(
        session,
        tenant_id=org.id,
        action="access_request.provision",
        resource_type="access_request",
        resource_id=row.id,
        request_id=getattr(http_request.state, "request_id", None),
        detail={"owner_email": owner_user.email},
    )
    # Email is a notification only; the secret is returned once to the
    # authenticated provisioning operator below. Queue both messages in the
    # same transaction as the tenant and credential records.
    email_service.send_async(
        "welcome_provisioned",
        [row.contact_email],
        {
            "organization_name": org.name,
            "plan_name": "Developer",
        },
        db=session,
        tenant_id=org.id,
        idempotency_key=f"access-request:{row.id}:welcome",
    )
    email_service.owner_notify(
        "provisioned_notice",
        {
            "organization_name": org.name,
            "contact_email": row.contact_email,
            "plan_name": "Developer",
            "prefix": credential.prefix,
            "tenant_id": org.id,
        },
        db=session,
        tenant_id=org.id,
        idempotency_key=f"access-request:{row.id}:owner-provisioned",
    )
    session.commit()
    return ProvisionOut(
        request=AccessRequestOut.of(row),
        tenant_id=org.id,
        credential_prefix=credential.prefix,
        bootstrap_api_key=raw_key,
        welcome_email_queued=True,
    )


def _unique_slug(session: Session, name: str) -> str:
    from sqlalchemy import func

    base = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-") or "workspace"
    base = base[:60]
    slug = base
    n = 1
    while session.scalar(
        select(func.count()).select_from(Organization).where(Organization.slug == slug)
    ):
        n += 1
        slug = f"{base}-{n}"
    return slug
