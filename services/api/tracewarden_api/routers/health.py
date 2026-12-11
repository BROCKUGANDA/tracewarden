"""Health and readiness endpoints (unauthenticated, outside /api/v1)."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from tracewarden_api.config import Settings

router = APIRouter(tags=["health"])


@router.get("/healthz", summary="Liveness probe")
def healthz(request: Request) -> dict[str, str]:
    # Report the version of the app instance actually serving (its
    # configured settings), not the process-global cached Settings.
    settings: Settings = request.app.state.settings
    return {"status": "ok", "version": settings.version}


@router.get("/readyz", summary="Readiness probe (checks required backing services)")
def readyz(request: Request, response: Response) -> dict[str, str]:
    factory = request.app.state.session_factory
    try:
        with factory() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        response.status_code = 503
        return {"status": "unavailable", "database": "error", "rate_limiter": "unknown"}
    try:
        request.app.state.rate_limiter.ping()
    except Exception:
        response.status_code = 503
        return {"status": "unavailable", "database": "ok", "rate_limiter": "error"}
    return {"status": "ok", "database": "ok", "rate_limiter": "ok"}
