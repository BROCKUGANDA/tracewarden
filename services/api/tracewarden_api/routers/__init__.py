"""HTTP routers."""

from tracewarden_api.routers import (
    access_requests,
    agents,
    analytics,
    audit,
    billing,
    benchmarks,
    credentials,
    evaluations,
    findings,
    gamma,
    health,
    incidents,
    me,
    notifications,
    oidc,
    organizations,
    policies,
    reports,
    tao,
    traces,
    usage,
    webhooks,
)

# Access requests come first: its POST route is public (no tenant key), so
# it must not be shadowed by any parameterized prefix above it.
API_ROUTERS = (
    access_requests.router,
    gamma.router,
    tao.router,
    oidc.router,
    organizations.router,
    me.router,
    notifications.router,
    credentials.router,
    agents.router,
    analytics.router,
    reports.router,
    traces.router,
    findings.router,
    evaluations.router,
    benchmarks.router,
    policies.router,
    incidents.router,
    audit.router,
    usage.router,
    webhooks.router,
    billing.router,
)

__all__ = ["API_ROUTERS", "health"]
