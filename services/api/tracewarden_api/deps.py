"""FastAPI dependencies: DB session, API-key auth, tenant+role resolution."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.config import Settings
from tracewarden_api.models import ApiCredential, Membership, Organization, Role, User
from tracewarden_api.problems import ProblemError
from tracewarden_api.scopes import SUPPORTED_API_SCOPES, required_scope_for_request
from tracewarden_api.security import key_prefix, verify_api_key

ROLE_RANK = {"viewer": 0, "analyst": 1, "admin": 2, "owner": 3}


@dataclass(frozen=True)
class Principal:
    """The authenticated caller and the tenant context it is acting in."""

    tenant_id: str
    org: Organization
    user: User
    role_slug: str
    credential_id: str
    scopes: tuple[str, ...]

    @property
    def role_rank(self) -> int:
        return ROLE_RANK.get(self.role_slug, -1)

    def has_role(self, minimum: str) -> bool:
        return self.role_rank >= ROLE_RANK[minimum]

    def has_scope(self, required: str) -> bool:
        """Fail closed unless the credential was explicitly granted the scope.

        ``*`` is the internal full-access marker (provisioned owner keys);
        API-created credentials cannot request it (schema-validated), so
        honoring it here cannot be used for scope escalation.
        """
        return "*" in self.scopes or required in self.scopes


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Session:
    factory = request.app.state.session_factory
    session = factory()
    try:
        yield session
    finally:
        session.close()


def _extract_key(request: Request) -> str | None:
    auth = request.headers.get("Authorization")
    if auth:
        scheme, _, value = auth.partition(" ")
        if scheme.lower() == "bearer" and value.strip():
            return value.strip()
        return None
    return request.headers.get("X-API-Key") or None


def get_principal(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> Principal:
    raw_key = _extract_key(request)
    if not raw_key:
        raise ProblemError(401, "not-authenticated", "Unauthorized", detail="Missing API key.")
    prefix = key_prefix(raw_key, settings.api_key_prefix_length)
    candidates = session.scalars(
        select(ApiCredential).where(ApiCredential.prefix == prefix, ApiCredential.revoked_at.is_(None))
    ).all()
    credential = next(
        (c for c in candidates if verify_api_key(raw_key, c.hashed_key)), None
    )
    if credential is None:
        raise ProblemError(401, "invalid-credential", "Unauthorized", detail="Invalid API key.")
    session.info["tenant_id"] = credential.tenant_id
    now = datetime.now(UTC)
    expires = credential.expires_at
    if expires is not None:
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if expires <= now:
            raise ProblemError(401, "expired-credential", "Unauthorized", detail="API key expired.")

    role, org, user = _resolve_identity(session, credential)

    credential.last_used_at = now
    session.commit()

    principal = Principal(
        tenant_id=credential.tenant_id,
        org=org,
        user=user,
        role_slug=role.slug,
        credential_id=credential.id,
        scopes=tuple(credential.scopes or ()),
    )
    _enforce_scope(principal, required_scope_for_request(request))
    _enforce_tenant_rate_limit(request, principal)
    return principal


def _enforce_tenant_rate_limit(request: Request, principal: Principal) -> None:
    """Apply one shared quota across every credential belonging to a tenant."""
    settings: Settings = request.app.state.settings
    if settings.rate_limit_per_minute <= 0:
        return
    limiter = request.app.state.rate_limiter
    try:
        decision = limiter.consume(
            f"tenant:{principal.tenant_id}", limit=settings.rate_limit_per_minute
        )
    except Exception as exc:
        request.state.rate_limit_backend_unavailable = True
        raise ProblemError(
            503,
            "rate-limit-unavailable",
            "Service Unavailable",
            detail="Request rate limiting is temporarily unavailable.",
        ) from exc

    request.state.tenant_rate_limit = decision
    if not decision.allowed:
        raise ProblemError(
            429,
            "rate-limited",
            "Too Many Requests",
            detail="Organization rate limit exceeded. Retry after the window resets.",
        )


def _resolve_identity(session: Session, credential: ApiCredential) -> tuple[Role, Organization, User]:
    """Active membership, role, org and user for a credential, or 403."""
    membership = session.scalar(
        select(Membership).where(
            Membership.tenant_id == credential.tenant_id,
            Membership.user_id == credential.user_id,
            Membership.status == "active",
        )
    )
    if membership is None:
        raise ProblemError(
            403, "no-active-membership", "Forbidden", detail="Credential's user is not an active member."
        )
    role = session.get(Role, membership.role_id)
    org = session.get(Organization, credential.tenant_id)
    if role is None or org is None or not org.is_active:
        raise ProblemError(403, "tenant-inactive", "Forbidden", detail="Organization is inactive.")
    user = session.get(User, credential.user_id)
    if user is None or not user.is_active:
        raise ProblemError(403, "user-inactive", "Forbidden", detail="User is inactive.")
    return role, org, user


def require_scope(scope: str | None = None):
    """Require an extra explicit scope; route scopes are checked by get_principal."""
    if scope is not None and scope not in SUPPORTED_API_SCOPES:
        raise ValueError(f"Unknown TRACEWARDEN API scope: {scope}")

    def dependency(
        principal: Principal = Depends(get_principal)
    ) -> Principal:
        _enforce_scope(principal, scope)
        return principal

    return dependency


def _enforce_scope(principal: Principal, required: str | None) -> None:
    if required is not None and not principal.has_scope(required):
        raise ProblemError(
            403,
            "insufficient-scope",
            "Forbidden",
            detail=f"Credential lacks required scope '{required}'.",
            extra={"required_scope": required},
        )


def require_role(minimum: str):
    def dependency(principal: Principal = Depends(require_scope())) -> Principal:
        if not principal.has_role(minimum):
            raise ProblemError(
                403,
                "insufficient-role",
                "Forbidden",
                detail=f"Requires role '{minimum}' or higher.",
            )
        return principal

    return dependency
