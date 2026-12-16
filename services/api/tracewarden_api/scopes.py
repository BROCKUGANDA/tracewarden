"""Credential scope catalog and route-to-scope mapping."""

from __future__ import annotations

from typing import Literal

from fastapi import Request

ApiScope = Literal[
    "api:read",
    "api:write",
    "traces:read",
    "traces:write",
    "agents:read",
    "agents:write",
    "findings:read",
    "findings:write",
    "credentials:read",
    "credentials:write",
    "organizations:read",
    "organizations:write",
    "benchmarks:read",
    "benchmarks:write",
    "policies:read",
    "policies:write",
    "incidents:read",
    "incidents:write",
    "notifications:read",
    "notifications:write",
    "audit:read",
    "usage:read",
    "webhooks:read",
    "webhooks:write",
    "billing:read",
    "billing:write",
    "tao:read",
    "tao:write",
    "subnet:read",
    "subnet:write",
]

SUPPORTED_API_SCOPES = frozenset(ApiScope.__args__)
DEFAULT_API_SCOPES: tuple[ApiScope, ...] = ("traces:read", "findings:read", "notifications:read")

# Marker granted only to the seeded public demo tenant. It is deliberately not
# in SUPPORTED_API_SCOPES: customers cannot request it through the credential
# API and no route requires it. The web dashboard uses it to decide whether
# fixture-backed views may render.
DEMO_SCOPE = "demo"

_SCOPE_RESOURCE_BY_PATH = {
    "traces": "traces",
    "agents": "agents",
    "analytics": "usage",
    "findings": "findings",
    "evaluations": "findings",
    "assistant": "findings",
    "graph": "findings",
    "api-credentials": "credentials",
    "organizations": "organizations",
    "projects": "organizations",
    "environments": "organizations",
    "settings": "organizations",
    "remediation": "incidents",
    "benchmarks": "benchmarks",
    "policies": "policies",
    "incidents": "incidents",
    "notifications": "notifications",
    "audit": "audit",
    "usage": "usage",
    "webhooks": "webhooks",
    "billing": "billing",
    "tao": "tao",
    "subnet": "subnet",
}
_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def required_scope_for_request(request: Request) -> str | None:
    """Return the least-privilege scope for a matched API v1 route.

    ``/me`` is intentionally unscoped so callers can inspect their identity
    and assigned scopes. Unmapped authenticated routes fail closed to the
    generic API scope instead of silently bypassing scope checks.
    """
    settings = getattr(request.app.state, "settings", None)
    prefix = str(getattr(settings, "api_v1_prefix", "/api/v1")).rstrip("/")
    # Use the externally matched URL: included APIRouter instances can retain
    # their pre-inclusion path in the ASGI route object on some FastAPI builds.
    route_path = request.url.path
    if not route_path.startswith(prefix + "/"):
        return None

    resource_path = route_path[len(prefix) + 1 :]
    resource = resource_path.split("/", 1)[0]
    if resource == "me":
        return None

    namespace = _SCOPE_RESOURCE_BY_PATH.get(resource, "api")
    action = "read" if request.method.upper() in _READ_METHODS else "write"
    return f"{namespace}:{action}"
