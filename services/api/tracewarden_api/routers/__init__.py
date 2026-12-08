"""HTTP routers."""

from tracewarden_api.routers import (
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

API_ROUTERS = (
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
