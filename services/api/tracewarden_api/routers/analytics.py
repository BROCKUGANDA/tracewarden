"""Analytics volume endpoints over the analytics store seam."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from tracewarden_api.config import Settings
from tracewarden_api.deps import Principal, get_settings_dep, require_scope
from tracewarden_api.services.analytics import get_analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


class TraceVolumeDay(BaseModel):
    date: date
    count: int


class TraceVolumeOut(BaseModel):
    backend: str
    days: int
    rows: list[TraceVolumeDay]


@router.get("/trace-volume", response_model=TraceVolumeOut)
def trace_volume(
    principal: Principal = Depends(require_scope()),
    settings: Settings = Depends(get_settings_dep),
    days: int = Query(30, ge=1, le=365),
) -> TraceVolumeOut:
    adapter = get_analytics(settings)
    rows = adapter.trace_volume(principal.tenant_id, days=days)
    return TraceVolumeOut(
        backend=adapter.backend,
        days=days,
        rows=[TraceVolumeDay(date=date.fromisoformat(r["date"]), count=int(r["count"])) for r in rows],
    )
