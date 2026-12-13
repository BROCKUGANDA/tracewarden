"""HTTP surface: auth enforcement, size limits, JSON handling."""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from conftest import make_challenge
from tracewarden_miner.analyzers import RuleBasedAnalyzer
from tracewarden_miner.auth import (
    HEADER_HOTKEY,
    HEADER_NONCE,
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    RequestAuthenticator,
    sign_request,
)
from tracewarden_miner.http_app import CHALLENGE_PATH, create_app
from tracewarden_miner.limits import ResourceLimits
from tracewarden_miner.service import MinerService

SECRET = b"0123456789abcdef0123456789abcdef"
HOTKEY = "5ValidatorHotkey"


@pytest.fixture
def client() -> TestClient:
    service = MinerService("miner-hk", RuleBasedAnalyzer(), limits=ResourceLimits(max_body_bytes=4000))
    auth = RequestAuthenticator({HOTKEY: SECRET})
    return TestClient(create_app(service, auth))


def _post(client: TestClient, payload: dict, *, nonce: str | None = None, tamper: bool = False,
          secret: bytes = SECRET):
    body = json.dumps(payload).encode()
    ts = str(int(time.time()))
    nonce = nonce or f"nonce-{time.time_ns()}"
    sig = sign_request(secret, "POST", CHALLENGE_PATH, ts, nonce, body)
    if tamper:
        body = body.replace(b"chal-1", b"chal-2")
    headers = {
        HEADER_HOTKEY: HOTKEY,
        HEADER_TIMESTAMP: ts,
        HEADER_NONCE: nonce,
        HEADER_SIGNATURE: sig,
        "content-type": "application/json",
    }
    return client.post(CHALLENGE_PATH, content=body, headers=headers)


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["analyzer"]["name"] == "rule-based"


def test_authenticated_challenge_returns_response(client, benign_events):
    r = _post(client, make_challenge(benign_events))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["challenge_id"] == "chal-1"
    assert data["protocol_version"] == "1.0.0"


def test_unauthenticated_rejected(client, benign_events):
    body = json.dumps(make_challenge(benign_events)).encode()
    r = client.post(CHALLENGE_PATH, content=body)
    assert r.status_code == 401


def test_tampered_body_rejected(client, benign_events):
    r = _post(client, make_challenge(benign_events), tamper=True)
    assert r.status_code == 401


def test_replay_rejected(client, benign_events):
    payload = make_challenge(benign_events)
    nonce = "replay-nonce-0000001"
    assert _post(client, payload, nonce=nonce).status_code == 200
    assert _post(client, payload, nonce=nonce).status_code == 401


def test_oversized_body_rejected(client, benign_events):
    events = benign_events * 50
    for i, e in enumerate(events):
        e = dict(e)
        e["event_id"] = f"e{i}"
        events[i] = e
    r = _post(client, make_challenge(events))
    assert r.status_code == 413


def test_invalid_json_rejected(client):
    body = b"not json"
    ts = str(int(time.time()))
    nonce = "nonce-invalid-json"
    sig = sign_request(SECRET, "POST", CHALLENGE_PATH, ts, nonce, body)
    headers = {
        HEADER_HOTKEY: HOTKEY,
        HEADER_TIMESTAMP: ts,
        HEADER_NONCE: nonce,
        HEADER_SIGNATURE: sig,
    }
    r = client.post(CHALLENGE_PATH, content=body, headers=headers)
    assert r.status_code == 400


def test_invalid_challenge_returns_422_with_issues(client, benign_events):
    payload = make_challenge(benign_events)
    del payload["deadline_ms"]
    r = _post(client, payload)
    assert r.status_code == 422
    assert r.json()["error"]["issues"]


def test_analysis_capacity_returns_retryable_overload(benign_events):
    started = threading.Event()
    release = threading.Event()

    class BlockingAnalyzer:
        name = "blocking"
        version = "0.1.0"

        def analyze(self, trace, context):
            started.set()
            release.wait(timeout=2)
            from tracewarden_miner.analyzers.base import AnalysisResult

            return AnalysisResult(verdict="benign", confidence=0.5)

    service = MinerService(
        "miner-hk",
        BlockingAnalyzer(),
        limits=ResourceLimits(max_concurrent_analyses=1),
    )
    client = TestClient(create_app(service, RequestAuthenticator({HOTKEY: SECRET})))
    payload = make_challenge(benign_events, deadline_ms=2000)

    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(_post, client, payload, nonce="capacity-first-0001")
        try:
            assert started.wait(timeout=1)
            overloaded = _post(client, payload, nonce="capacity-second-0001")
            assert overloaded.status_code == 503
            assert overloaded.headers["Retry-After"] == "1"
            assert overloaded.json()["error"]["code"] == "analysis_capacity_exceeded"
        finally:
            release.set()
        assert first.result(timeout=2).status_code == 200
