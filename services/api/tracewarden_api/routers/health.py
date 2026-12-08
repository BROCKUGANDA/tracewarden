"""Health and readiness endpoints (unauthenticated, outside /api/v1)."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from tracewarden_api.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/healthz", summary="Liveness probe")
def healthz() -> dict[str, str]:
    return {"status": "ok", "version": get_settings().version}


@router.get("/readyz", summary="Readiness probe (checks the database)")
def readyz(request: Request, response: Response) -> dict[str, str]:
    factory = request.app.state.session_factory
    try:
        with factory() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        response.status_code = 503
        return {"status": "unavailable", "database": "error"}
    return {"status": "ok", "database": "ok"}
