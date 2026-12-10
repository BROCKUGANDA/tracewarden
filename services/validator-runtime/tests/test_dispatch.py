"""Challenge issuing and signed dispatch."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json

import httpx
from conftest import FakeFleet
from tracewarden_validator.challenge import issue_challenge
from tracewarden_validator.dispatch import (
    CHALLENGE_PATH,
    ChallengeDispatcher,
    DispatchTarget,
    auth_headers,
)


def test_issue_challenge_shape(malicious_case):
    issued = issue_challenge(malicious_case, deadline_ms=1234, rotation_id="r1")
    assert issued.payload["challenge_id"] == issued.challenge_id
    assert issued.payload["deadline_ms"] == 1234
    assert len(issued.payload["nonce"]) >= 16  # type: ignore[arg-type]
    # Ground truth never leaks into the wire payload.
    serialized = json.dumps(issued.payload)
    assert "ground_truth" not in serialized
    assert "privilege_boundary_violation" not in serialized


def test_challenges_are_unique(malicious_case):
    a = issue_challenge(malicious_case, deadline_ms=1000, rotation_id="r")
    b = issue_challenge(malicious_case, deadline_ms=1000, rotation_id="r")
    assert a.challenge_id != b.challenge_id and a.nonce != b.nonce


def test_auth_headers_signature_matches_miner_contract():
    secret = b"s" * 32
    body = b'{"a":1}'
    headers = auth_headers(secret, "hk", "nonce-0000000001", body, now=1_800_000_000)
    expected = hmac.new(
        secret,
        "\n".join(["POST", CHALLENGE_PATH, "1800000000", "nonce-0000000001", hashlib.sha256(body).hexdigest()]).encode(),
        hashlib.sha256,
    ).hexdigest()
    assert headers["X-Tracewarden-Signature"] == expected
    assert headers["X-Tracewarden-Timestamp"] == "1800000000"


def test_dispatch_success_and_ordering(secrets):
    fleet = FakeFleet(secrets, routes={"a": "miner-honest", "b": "miner-noisy"})
    fleet.set("miner-honest", lambda ch, hk: httpx.Response(200, json={"miner_hotkey": hk}))
    fleet.set("miner-noisy", lambda ch, hk: httpx.Response(200, json={"miner_hotkey": hk}))
    targets = [
        DispatchTarget("miner-honest", "http://a", secrets["miner-honest"]),
        DispatchTarget("miner-noisy", "http://b", secrets["miner-noisy"]),
    ]
    dispatcher = ChallengeDispatcher(timeout_s=5, transport=fleet.transport())
    outcomes = asyncio.run(dispatcher.dispatch(targets, {"challenge_id": "c1"}, "nonce-0000000001"))
    assert [o.hotkey for o in outcomes] == ["miner-honest", "miner-noisy"]
    assert all(o.ok for o in outcomes)


def test_dispatch_bad_signature_rejected_by_fleet(secrets):
    fleet = FakeFleet(secrets, routes={"a": "miner-honest", "b": "miner-noisy"})
    fleet.set("miner-honest", lambda ch, hk: httpx.Response(200, json={}))
    target = DispatchTarget("miner-honest", "http://a", b"wrong-secret-wrong-secret-wrong!")
    dispatcher = ChallengeDispatcher(timeout_s=5, transport=fleet.transport())
    [outcome] = asyncio.run(dispatcher.dispatch([target], {"challenge_id": "c1"}, "nonce-0000000001"))
    assert not outcome.ok and outcome.status_code == 401


def test_dispatch_timeout(secrets):
    fleet = FakeFleet(secrets, routes={"a": "miner-slow"})

    def slow(ch, hk):
        raise httpx.ReadTimeout("slow")

    fleet.set("miner-slow", slow)
    target = DispatchTarget("miner-slow", "http://a", secrets["miner-slow"])
    dispatcher = ChallengeDispatcher(timeout_s=5, transport=fleet.transport())
    [outcome] = asyncio.run(dispatcher.dispatch([target], {"challenge_id": "c1"}, "nonce-0000000001"))
    assert not outcome.ok and outcome.error == "timeout"


def test_oversized_response_rejected(secrets):
    fleet = FakeFleet(secrets, routes={"a": "miner-honest", "b": "miner-noisy"})
    fleet.set("miner-honest", lambda ch, hk: httpx.Response(200, content=b"x" * 2000))
    target = DispatchTarget("miner-honest", "http://a", secrets["miner-honest"])
    dispatcher = ChallengeDispatcher(timeout_s=5, transport=fleet.transport())
    [outcome] = asyncio.run(
        dispatcher.dispatch([target], {"challenge_id": "c1"}, "nonce-0000000001", max_response_bytes=1000)
    )
    assert not outcome.ok and "exceeds limit" in (outcome.error or "")


def test_max_concurrency_limits_connections(secrets):
    fleet = FakeFleet(secrets, routes={"a": "miner-honest", "b": "miner-noisy"})
    active = {"now": 0, "peak": 0}

    def tracking(ch, hk):
        active["now"] += 1
        active["peak"] = max(active["peak"], active["now"])
        active["now"] -= 1
        return httpx.Response(200, json={})

    for hk in secrets:
        fleet.set(hk, tracking)
    targets = [DispatchTarget(hk, f"http://{hk}", s) for hk, s in secrets.items()]
    dispatcher = ChallengeDispatcher(timeout_s=5, max_concurrency=1, transport=fleet.transport())
    asyncio.run(dispatcher.dispatch(targets, {"challenge_id": "c1"}, "nonce-0000000001"))
    assert active["peak"] == 1
