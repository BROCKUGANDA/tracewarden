"""ClickHouse HTTP adapter contract: param binding, aggregation, fail-closed."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx
import pytest

from tracewarden_api.problems import ProblemError
from tracewarden_api.services.analytics import ClickHouseAnalyticsAdapter


def test_insert_binds_params_as_url_parameters_not_body():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["params"] = dict(request.url.params)
        seen["body"] = request.read()
        return httpx.Response(200, text="")

    adapter = ClickHouseAnalyticsAdapter(
        "http://clickhouse:8123", transport=httpx.MockTransport(handler)
    )
    adapter.record_ingestion("tenant-a", when=datetime(2026, 12, 10, tzinfo=UTC))

    assert seen["params"]["param_tenant_id"] == "tenant-a"
    assert seen["params"]["param_day"] == "2026-12-10"
    assert "INSERT INTO tracewarden.trace_ingestion_daily" in seen["params"]["query"]
    assert seen["body"] == b""


def test_select_aggregates_rows_and_zero_fills_missing_days():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["param_tenant_id"] == "tenant-a"
        today = datetime.now(UTC).date().isoformat()
        payload = {"data": [{"day": today, "count": "3"}]}
        return httpx.Response(200, text=json.dumps(payload))

    adapter = ClickHouseAnalyticsAdapter(
        "http://clickhouse:8123", transport=httpx.MockTransport(handler)
    )
    rows = adapter.trace_volume("tenant-a", days=3)
    assert [r["count"] for r in rows] == [0, 0, 3]


def test_upstream_failure_fails_closed_with_503():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    adapter = ClickHouseAnalyticsAdapter(
        "http://clickhouse:8123", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(ProblemError) as error:
        adapter.trace_volume("tenant-a", days=1)
    assert error.value.code == "analytics-unavailable"
    assert error.value.status_code == 503
