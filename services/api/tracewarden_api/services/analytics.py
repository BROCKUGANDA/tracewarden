"""Analytics store seam: local bounded adapter or ClickHouse over HTTP.

The API deliberately carries no ClickHouse driver. When
``TRACEWARDEN_CLICKHOUSE_URL`` is unset, a bounded in-process adapter serves
development and tests (counts reset on restart and are labelled as such by
the endpoint's ``backend`` field). When set, queries go to the ClickHouse
HTTP interface against ``tracewarden.trace_ingestion_daily``; failures
surface as 503 problem responses, never as fabricated zero rows.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Protocol

import httpx

from tracewarden_api.config import Settings
from tracewarden_api.problems import ProblemError

_TABLE = "tracewarden.trace_ingestion_daily"


class AnalyticsAdapter(Protocol):
    backend: str

    def record_ingestion(self, tenant_id: str, *, when: datetime | None = None) -> None: ...

    def trace_volume(self, tenant_id: str, *, days: int) -> list[dict]: ...


class LocalAnalyticsAdapter:
    """Bounded per-tenant daily counters for development and tests."""

    backend = "local"

    def __init__(self, *, max_tenants: int = 1024) -> None:
        self._lock = threading.Lock()
        self._counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self._max_tenants = max_tenants

    def record_ingestion(self, tenant_id: str, *, when: datetime | None = None) -> None:
        day = (when or datetime.now(UTC)).date().isoformat()
        with self._lock:
            if tenant_id not in self._counts and len(self._counts) >= self._max_tenants:
                return
            self._counts[tenant_id][day] += 1

    def trace_volume(self, tenant_id: str, *, days: int) -> list[dict]:
        end = datetime.now(UTC).date()
        start = end - timedelta(days=days - 1)
        with self._lock:
            counts = dict(self._counts.get(tenant_id, {}))
        rows: list[dict] = []
        cursor = start
        while cursor <= end:
            key = cursor.isoformat()
            rows.append({"date": key, "count": int(counts.get(key, 0))})
            cursor += timedelta(days=1)
        return rows


class ClickHouseAnalyticsAdapter:
    """ClickHouse HTTP adapter; tenant id is bound as a query parameter."""

    backend = "clickhouse"

    def __init__(
        self,
        base_url: str,
        *,
        timeout_seconds: float = 5.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._transport = transport

    def _query(self, sql: str, params: dict[str, str]) -> str:
        try:
            with httpx.Client(
                timeout=self._timeout, follow_redirects=False, trust_env=False,
                transport=self._transport,
            ) as client:
                # ClickHouse binds {name:Type} placeholders from param_<name>
                # URL parameters; the POST body is the (empty) insert payload.
                response = client.post(
                    self._base_url + "/",
                    params={
                        "query": sql,
                        **{f"param_{k}": v for k, v in params.items()},
                    },
                    content=b"",
                )
        except httpx.HTTPError as exc:
            raise ProblemError(
                503, "analytics-unavailable", "Service Unavailable",
                detail="The analytics store is temporarily unavailable.",
            ) from exc
        if response.status_code >= 400:
            raise ProblemError(
                503, "analytics-unavailable", "Service Unavailable",
                detail="The analytics store rejected the query.",
            )
        return response.text

    def record_ingestion(self, tenant_id: str, *, when: datetime | None = None) -> None:
        day = (when or datetime.now(UTC)).date().isoformat()
        self._query(
            f"INSERT INTO {_TABLE} (tenant_id, day, ingestions) VALUES "
            "({tenant_id:String}, {day:Date}, 1)",
            {"tenant_id": tenant_id, "day": day},
        )

    def trace_volume(self, tenant_id: str, *, days: int) -> list[dict]:
        end = datetime.now(UTC).date()
        start = end - timedelta(days=days - 1)
        sql = (
            "SELECT day, sum(ingestions) AS count FROM " + _TABLE + " "
            "WHERE tenant_id = {tenant_id:String} AND day >= {start:Date} "
            "AND day <= {end:Date} GROUP BY day ORDER BY day FORMAT JSON"
        )
        # ClickHouse JSONEachRow-style payloads ride in the JSON envelope's
        # data rows when FORMAT JSON is used.
        import json

        text = self._query(
            sql,
            {
                "tenant_id": tenant_id,
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
        try:
            payload = json.loads(text)
            rows = payload.get("data", []) if isinstance(payload, dict) else payload
        except (ValueError, AttributeError) as exc:
            raise ProblemError(
                503, "analytics-unavailable", "Service Unavailable",
                detail="The analytics store returned an invalid response.",
            ) from exc
        by_day = {str(r.get("day")): int(r.get("count", 0)) for r in rows if isinstance(r, dict)}
        out: list[dict] = []
        cursor = start
        while cursor <= end:
            key = cursor.isoformat()
            out.append({"date": key, "count": by_day.get(key, 0)})
            cursor += timedelta(days=1)
        return out


_cache: dict[str, AnalyticsAdapter] = {}
_cache_lock = threading.Lock()


def get_analytics(settings: Settings) -> AnalyticsAdapter:
    key = settings.clickhouse_url or ""
    with _cache_lock:
        adapter = _cache.get(key)
        if adapter is None:
            if key:
                adapter = ClickHouseAnalyticsAdapter(
                    key, timeout_seconds=settings.clickhouse_timeout_seconds
                )
            else:
                adapter = LocalAnalyticsAdapter()
            _cache[key] = adapter
        return adapter
