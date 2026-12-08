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

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        bootstrap_roles(session_factory)
        bootstrap_plans(session_factory, settings)
        yield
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
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        contact={"name": "TRACEWARDEN", "url": "https://tracewarden.dev"},
        license_info={"name": "Proprietary"},
        lifespan=lifespan,
        servers=[{"url": "/", "description": "Current deployment"}],
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory

    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        RateLimitMiddleware, limit_per_minute=settings.rate_limit_per_minute
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        # Restrict to the methods the API actually implements (OWASP: least
        # privilege on the CORS surface; OPTIONS stays for preflights).
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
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
