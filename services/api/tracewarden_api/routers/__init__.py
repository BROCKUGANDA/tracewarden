"""HTTP routers."""

from tracewarden_api.routers import (
    access_requests,
    audit,
    billing,
    benchmarks,
    credentials,
    findings,
    health,
    incidents,
    me,
    organizations,
    policies,
    traces,
    usage,
    webhooks,
)

# Access requests come first: its POST route is public (no tenant key), so
# it must not be shadowed by any parameterized prefix above it.
API_ROUTERS = (
    access_requests.router,
    organizations.router,
    me.router,
    credentials.router,
    traces.router,
    findings.router,
    benchmarks.router,
    policies.router,
    incidents.router,
    audit.router,
    usage.router,
    webhooks.router,
    billing.router,
)

__all__ = ["API_ROUTERS", "health"]
