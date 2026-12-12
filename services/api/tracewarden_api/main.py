"""TRACEWARDEN enterprise API application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from tracewarden_api.config import Settings, get_settings
from tracewarden_api.db import create_db_engine, create_session_factory
from tracewarden_api.middleware import (
    RequestBodyLimitMiddleware,
    RateLimitMiddleware,
    RequestIdMiddleware,
    SecurityHeadersMiddleware,
)
from tracewarden_api.problems import (
    ProblemError,
    http_exception_handler,
    problem_error_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from tracewarden_api.rate_limiting import create_rate_limiter
from tracewarden_api.routers import API_ROUTERS, health


def bootstrap_roles(factory: Any) -> None:
    """Ensure the fixed role catalog exists. Roles are global, not tenant data."""
    from sqlalchemy import select

    from tracewarden_api.models import Role

    catalog = [
        ("owner", "Owner", "Full control including billing and ownership transfer.", 3),
        ("admin", "Admin", "Manage members, credentials, policies and settings.", 2),
        ("analyst", "Analyst", "Ingest traces, run analysis, triage findings.", 1),
        ("viewer", "Viewer", "Read-only access to tenant data.", 0),
    ]
    with factory() as session:
        existing = {r.slug for r in session.scalars(select(Role)).all()}
        for slug, name, description, rank in catalog:
            if slug not in existing:
                session.add(Role(slug=slug, name=name, description=description, rank=rank))
        session.commit()


def bootstrap_plans(factory: Any, settings: Settings) -> None:
    """Seed the plan catalog (config/plans.yaml) into subscription_plans."""
    from tracewarden_api.commercial.plans import load_catalog, seed_catalog

    catalog = load_catalog(settings.plan_catalog_path or None)
    with factory() as session:
        seed_catalog(session, catalog)
        session.commit()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = create_db_engine(settings)
    session_factory = create_session_factory(engine)
    rate_limiter = create_rate_limiter(
        backend=settings.rate_limit_backend,
        redis_url=settings.redis_url,
        connect_timeout_seconds=settings.redis_connect_timeout_seconds,
        socket_timeout_seconds=settings.redis_socket_timeout_seconds,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            # Fail startup rather than serving production requests without the
            # shared quota backend.
            rate_limiter.ping()
            bootstrap_roles(session_factory)
            bootstrap_plans(session_factory, settings)
            yield
        finally:
            rate_limiter.close()
            engine.dispose()

    app = FastAPI(
        title="TRACEWARDEN API",
        version="0.1.0",
        summary="Multi-tenant AI-agent security intelligence: trace analysis, findings and governance.",
        description=(
            "The enterprise API for TRACEWARDEN. Authenticate with an API key "
            "(`Authorization: Bearer <key>` or `X-API-Key`). Every tenant-scoped "
            "resource is isolated by organization."
        ),
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None if settings.environment == "production" else "/redoc",
        openapi_url=None if settings.environment == "production" else "/openapi.json",
        contact={"name": "TRACEWARDEN", "url": "https://tracewarden.dev"},
        license_info={"name": "Proprietary"},
        lifespan=lifespan,
        servers=[{"url": "/", "description": "Current deployment"}],
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.rate_limiter = rate_limiter

    # Add the body cap first so request IDs, rate-limit headers, cache policy,
    # security headers, and CORS still wrap its early 400/413 responses.
    app.add_middleware(
        RequestBodyLimitMiddleware,
        max_body_bytes=settings.max_request_body_bytes,
        scope=settings.api_v1_prefix,
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        RateLimitMiddleware,
        limit_per_minute=settings.rate_limit_per_minute,
        scope=f"{settings.api_v1_prefix.rstrip('/')}/",
        limiter=rate_limiter,
    )
    app.add_middleware(
        SecurityHeadersMiddleware,
        hsts_enabled=settings.environment.casefold() == "production",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        # Restrict to the methods the API actually implements (OWASP: least
        # privilege on the CORS surface; OPTIONS stays for preflights).
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "X-API-Key", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
    )

    app.add_exception_handler(ProblemError, problem_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)

    app.include_router(health.router)
    for router in API_ROUTERS:
        app.include_router(router, prefix=settings.api_v1_prefix)

    return app


app = create_app()
