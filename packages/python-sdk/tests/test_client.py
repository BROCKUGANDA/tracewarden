"""Tests for the Python SDK using httpx.MockTransport (no network)."""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pytest

from tracewarden_core.models import Trace, TraceEvent
from tracewarden_sdk import (
    AsyncTracewardenClient,
    RetryOptions,
    TracewardenAuthError,
    TracewardenClient,
    TracewardenNotFoundError,
    TracewardenUnavailableError,
    TracewardenValidationError,
    backoff_delay,
    parse_retry_after,
)
from tracewarden_sdk.retry import RetryOptions as RetryOptionsFromModule

FAST = RetryOptions(max_attempts=3, base_delay_s=0.0, max_delay_s=0.0, jitter=0.0)


def make_trace() -> Trace:
    return Trace(
        trace_id="t1",
        schema_version="1.0.0",
        source_system="test",
        submitted_at="2026-01-01T00:00:00Z",
        events=[
            TraceEvent(
                event_id="e1",
                trace_id="t1",
                timestamp="2026-01-01T00:00:01Z",
                actor="agent",
                action="tool_call",
                source_system="test",
            )
        ],
    )


class Recorder:
    """Transport handler that records requests and replays scripted responses."""

    def __init__(self, responses: list[httpx.Response | Callable[[httpx.Request], httpx.Response]]) -> None:
        self.responses = responses
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        idx = min(len(self.requests) - 1, len(self.responses) - 1)
        item = self.responses[idx]
        return item(request) if callable(item) else item


def client_for(recorder: Recorder, **kwargs: object) -> TracewardenClient:
    return TracewardenClient(
        "https://api.test/",
        transport=httpx.MockTransport(recorder),
        retry=FAST,
        **kwargs,  # type: ignore[arg-type]
    )


def finding_json(fid: str) -> dict[str, object]:
    return {
        "finding_id": fid,
        "category": "prompt_injection",
        "severity": "high",
        "confidence": 0.9,
        "evidence": [],
        "verification_status": "pending",
    }


def test_health_sends_auth_and_parses() -> None:
    rec = Recorder([httpx.Response(200, json={"status": "ok", "version": "0.1.0"})])
    with client_for(rec, auth="secret") as client:
        health = client.health()
    assert health.status == "ok"
    assert rec.requests[0].url.path == "/healthz"
    assert rec.requests[0].headers["authorization"] == "Bearer secret"


def test_submit_trace_posts_json() -> None:
    rec = Recorder([httpx.Response(200, json={"trace_id": "t1", "accepted": True, "event_count": 1, "findings": []})])
    with client_for(rec) as client:
        result = client.submit_trace(make_trace())
    assert result.accepted is True
    req = rec.requests[0]
    assert req.method == "POST"
    assert req.headers["content-type"] == "application/json"
    sent = json.loads(req.content)
    assert sent["trace_id"] == "t1" and sent["events"][0]["event_id"] == "e1"


def test_all_findings_follows_cursor() -> None:
    rec = Recorder(
        [
            httpx.Response(200, json={"items": [finding_json("f1")], "next_cursor": "c2"}),
            httpx.Response(200, json={"items": [finding_json("f2")], "next_cursor": None}),
        ]
    )
    with client_for(rec) as client:
        findings = client.all_findings()
    assert [f.finding_id for f in findings] == ["f1", "f2"]
    assert len(rec.requests) == 2


def test_401_becomes_auth_error() -> None:
    rec = Recorder([httpx.Response(401, json={"code": "unauthorized", "message": "bad key"})])
    with client_for(rec) as client:
        with pytest.raises(TracewardenAuthError) as info:
            client.health()
    assert info.value.status == 401
    assert info.value.code == "unauthorized"


def test_404_becomes_not_found() -> None:
    rec = Recorder([httpx.Response(404, json={"message": "missing"})])
    with client_for(rec) as client:
        with pytest.raises(TracewardenNotFoundError):
            client.list_findings()


def test_schema_drift_becomes_validation_error() -> None:
    rec = Recorder([httpx.Response(200, json={"unexpected": True})])
    with client_for(rec) as client:
        with pytest.raises(TracewardenValidationError) as info:
            client.health()
    assert info.value.issues


def test_retries_503_then_succeeds() -> None:
    rec = Recorder([httpx.Response(503, json={"message": "down"}), httpx.Response(200, json={"status": "ok"})])
    with client_for(rec) as client:
        health = client.health()
    assert health.status == "ok"
    assert len(rec.requests) == 2


def test_exhausts_retries_and_raises_unavailable() -> None:
    rec = Recorder([httpx.Response(502, json={"message": "down"})])
    with client_for(rec) as client:
        with pytest.raises(TracewardenUnavailableError):
            client.health()
    assert len(rec.requests) == 3


def test_does_not_retry_400() -> None:
    rec = Recorder([httpx.Response(400, json={"message": "bad"})])
    with client_for(rec) as client:
        with pytest.raises(Exception):
            client.submit_trace(make_trace())
    assert len(rec.requests) == 1


def test_honors_retry_after_header() -> None:
    rec = Recorder(
        [
            httpx.Response(429, json={"message": "slow"}, headers={"retry-after": "0"}),
            httpx.Response(200, json={"status": "ok"}),
        ]
    )
    with client_for(rec) as client:
        assert client.health().status == "ok"


def test_network_error_is_wrapped() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    rec = Recorder([boom])
    with client_for(rec) as client:
        with pytest.raises(Exception) as info:
            client.health()
    assert info.value.__class__.__name__ == "TracewardenNetworkError"


@pytest.mark.asyncio
async def test_async_client_roundtrip() -> None:
    rec = Recorder([httpx.Response(200, json={"status": "ok"})])
    async with AsyncTracewardenClient(
        "https://api.test", transport=httpx.MockTransport(rec), retry=FAST
    ) as client:
        health = await client.health()
    assert health.status == "ok"


@pytest.mark.asyncio
async def test_async_client_retries() -> None:
    rec = Recorder([httpx.Response(503, json={}), httpx.Response(200, json={"status": "ok"})])
    async with AsyncTracewardenClient(
        "https://api.test", transport=httpx.MockTransport(rec), retry=FAST
    ) as client:
        assert (await client.health()).status == "ok"
    assert len(rec.requests) == 2


def test_backoff_grows_then_caps() -> None:
    opts = RetryOptions(base_delay_s=0.1, max_delay_s=1.0, factor=2.0, jitter=0.0)
    assert backoff_delay(1, opts, rng=lambda: 0) == pytest.approx(0.1)
    assert backoff_delay(2, opts, rng=lambda: 0) == pytest.approx(0.2)
    assert backoff_delay(20, opts, rng=lambda: 0) == pytest.approx(1.0)


def test_parse_retry_after_seconds_and_date() -> None:
    assert parse_retry_after("2") == 2.0
    assert parse_retry_after(None) is None
    assert parse_retry_after("garbage") is None


def test_retry_options_validation() -> None:
    with pytest.raises(ValueError):
        RetryOptions(max_attempts=0)
    with pytest.raises(ValueError):
        RetryOptionsFromModule(jitter=1.5)
