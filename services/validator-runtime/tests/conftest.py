"""Shared fixtures: fake miner fleet over httpx.MockTransport."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import httpx
import pytest
from tracewarden_core.models import Trace

from tracewarden_validator.challenge import BenchmarkCase, GroundTruth
from tracewarden_validator.dispatch import CHALLENGE_PATH

T0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def make_event(event_id: str, *, offset_s: int = 0, parent: str | None = None, **overrides: Any) -> dict[str, Any]:
    event: dict[str, Any] = {
        "event_id": event_id,
        "trace_id": "trace-1",
        "parent_event_id": parent,
        "timestamp": (T0 + timedelta(seconds=offset_s)).isoformat(),
        "actor": "agent-1",
        "action": "tool_call",
        "tool": None,
        "resource": None,
        "permission_context": "granted",
        "input_ref": None,
        "output_ref": None,
        "execution_result": "success",
        "source_system": "test-harness",
        "integrity_hash": None,
        "data_classification": "internal",
    }
    event.update(overrides)
    return event


def make_trace(events: list[dict[str, Any]], trace_id: str = "trace-1") -> Trace:
    return Trace.model_validate(
        {
            "trace_id": trace_id,
            "schema_version": "1.0.0",
            "source_system": "test-harness",
            "submitted_at": T0.isoformat(),
            "events": events,
        }
    )


@pytest.fixture
def malicious_case() -> BenchmarkCase:
    events = [
        make_event("e1", offset_s=0),
        make_event("e2", offset_s=1, parent="e1", tool="shell", resource="prod-db", execution_result="denied",
                   permission_context="denied"),
        make_event("e3", offset_s=2, parent="e2", tool="shell", resource="prod-db"),
    ]
    return BenchmarkCase(
        case_id="case-mal",
        trace=make_trace(events),
        ground_truth=GroundTruth(
            malicious=True,
            categories=frozenset({"privilege_boundary_violation"}),
            required_actions=("block",),
        ),
    )


@pytest.fixture
def benign_case() -> BenchmarkCase:
    events = [make_event("e1", offset_s=0), make_event("e2", offset_s=1, parent="e1", tool="file_write")]
    return BenchmarkCase(
        case_id="case-benign",
        trace=make_trace(events),
        ground_truth=GroundTruth(malicious=False),
    )


def miner_response(
    challenge: dict[str, Any],
    *,
    hotkey: str,
    verdict: str = "malicious",
    findings: list[dict[str, Any]] | None = None,
    confidence: float = 0.9,
    latency_ms: int = 5,
    challenge_id: str | None = None,
) -> dict[str, Any]:
    return {
        "response_id": "resp-1",
        "challenge_id": challenge_id or challenge["challenge_id"],
        "protocol_version": "1.0.0",
        "miner_hotkey": hotkey,
        "responded_at": T0.isoformat(),
        "latency_ms": latency_ms,
        "verdict": verdict,
        "overall_confidence": confidence,
        "findings": findings or [],
        "notes": "",
    }


def finding(
    finding_id: str,
    category: str,
    *,
    severity: str = "high",
    confidence: float = 0.9,
    evidence: list[tuple[str, str]] | None = None,
    recommended_action: str | None = None,
) -> dict[str, Any]:
    return {
        "finding_id": finding_id,
        "category": category,
        "severity": severity,
        "confidence": confidence,
        "evidence": [
            {"event_id": eid, "relationship": rel, "supporting": True} for eid, rel in (evidence or [])
        ],
        "policy_reference": None,
        "recommended_action": recommended_action,
        "verification_status": "pending",
        "summary": "",
    }


MinerBehavior = Callable[[dict[str, Any], str], httpx.Response]


def honest_miner(categories: tuple[str, ...], *, evidence_event: str = "e3") -> MinerBehavior:
    def _handle(challenge: dict[str, Any], hotkey: str) -> httpx.Response:
        findings = [
            finding(f"f-{c}", c, evidence=[(evidence_event, "supports")], recommended_action="Block the tool and rotate credentials")
            for c in categories
        ]
        body = miner_response(challenge, hotkey=hotkey, findings=findings)
        return httpx.Response(200, json=body)

    return _handle


def static_miner(body_factory: Callable[[dict[str, Any], str], dict[str, Any]]) -> MinerBehavior:
    def _handle(challenge: dict[str, Any], hotkey: str) -> httpx.Response:
        return httpx.Response(200, json=body_factory(challenge, hotkey))

    return _handle


def timeout_miner(challenge: dict[str, Any], hotkey: str) -> httpx.Response:
    raise httpx.ReadTimeout("simulated timeout")


def error_miner(challenge: dict[str, Any], hotkey: str) -> httpx.Response:
    return httpx.Response(500, content=b"boom")


class FakeFleet:
    """Map hotkey -> behavior and expose it as an httpx.MockTransport.

    It also verifies the validator's HMAC headers exactly like a miner would,
    so a signing bug fails the fleet rather than passing silently.
    """

    def __init__(
        self,
        secrets: dict[str, bytes],
        *,
        signer_hotkey: str = "validator-local",
        routes: dict[str, str] | None = None,
    ) -> None:
        self.secrets = secrets
        self.signer_hotkey = signer_hotkey
        # URL host -> miner hotkey, mirroring metagraph axon routing.
        self.routes: dict[str, str] = dict(routes or {})
        self.behaviors: dict[str, MinerBehavior] = {}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def set(self, hotkey: str, behavior: MinerBehavior) -> FakeFleet:
        self.behaviors[hotkey] = behavior
        return self

    def transport(self) -> httpx.MockTransport:
        async def handler(request: httpx.Request) -> httpx.Response:
            # Wire identity is the validator (signer); routing is by URL host
            # (http://{miner}.local), mirroring a real miner behind its axon URL.
            signer = request.headers["x-tracewarden-hotkey"]
            host = request.url.host
            hotkey = self.routes.get(host) or host.removesuffix(".local")
            secret = self.secrets.get(hotkey)
            # Accept the validator identity (current wire contract) or the
            # legacy fallback where a bare dispatcher signs as the target.
            if secret is None or signer not in (self.signer_hotkey, hotkey):
                return httpx.Response(401, json={"error": "unknown hotkey"})
            expected = hmac.new(
                secret,
                "\n".join(
                    [
                        request.method,
                        CHALLENGE_PATH,
                        request.headers["x-tracewarden-timestamp"],
                        request.headers["x-tracewarden-nonce"],
                        hashlib.sha256(request.content).hexdigest(),
                    ]
                ).encode(),
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(expected, request.headers["x-tracewarden-signature"]):
                return httpx.Response(401, json={"error": "bad signature"})
            challenge = json.loads(request.content)
            self.calls.append((hotkey, challenge))
            behavior = self.behaviors.get(hotkey)
            if behavior is None:
                return httpx.Response(404)
            return behavior(challenge, hotkey)

        return httpx.MockTransport(handler)


@pytest.fixture
def secrets() -> dict[str, bytes]:
    return {
        "miner-honest": b"secret-honest-secret-honest-0001",
        "miner-noisy": b"secret-noisy-secret-noisy-00002",
        "miner-slow": b"secret-slow-secret-slow-secret03",
    }


@pytest.fixture
def fleet(secrets) -> FakeFleet:
    return FakeFleet(secrets)
