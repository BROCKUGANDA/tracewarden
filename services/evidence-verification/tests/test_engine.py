"""Engine aggregation and API surface."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid

from conftest import make_event, make_finding, make_response, make_trace
from fastapi.testclient import TestClient
from tracewarden_core.evidence import verify_response as core_verify_response

from tracewarden_evidence.app import create_app
from tracewarden_evidence.engine import VerificationEngine
from tracewarden_evidence.verdicts import CHECKS_VERSION, VERIFICATION_SCHEMA_VERSION

_SECRET = "test-evidence-secret"


def _signed_headers(method: str, path: str, body: bytes) -> dict[str, str]:
    timestamp = str(int(time.time()))
    nonce = uuid.uuid4().hex
    canonical = "\n".join(
        (
            "tracewarden-internal-request-v1",
            method.upper(),
            path,
            "tenant-1",
            timestamp,
            nonce,
            hashlib.sha256(body).hexdigest(),
        )
    ).encode()
    signature = hmac.new(_SECRET.encode(), canonical, hashlib.sha256).hexdigest()
    return {
        "X-Tracewarden-Tenant": "tenant-1",
        "X-Tracewarden-Timestamp": timestamp,
        "X-Tracewarden-Nonce": nonce,
        "X-Tracewarden-Signature": signature,
        "Content-Type": "application/json",
    }


def _client() -> TestClient:
    return TestClient(create_app(shared_secret=_SECRET))


def _trace():
    return make_trace(
        [
            make_event("e1", offset_s=0, action="read_external_content", tool="web_fetch"),
            make_event("e2", offset_s=1, parent="e1", tool="shell", permission_context="denied", execution_result="denied"),
        ]
    )


def test_verdicts_are_versioned():
    verdict = VerificationEngine().verify_response(_trace(), make_response([make_finding()]))
    assert verdict.verification_schema_version == VERIFICATION_SCHEMA_VERSION
    assert verdict.checks_version == CHECKS_VERSION
    assert verdict.provenance.checks_version == CHECKS_VERSION
    assert verdict.verification_run_id.startswith("vr-")


def test_provenance_records_miner_and_versions():
    verdict = VerificationEngine().verify_response(
        _trace(), make_response([make_finding()]), run_id="vr-fixed", model_version="m-7", benchmark_version="bench-3"
    )
    p = verdict.provenance
    assert (p.miner_hotkey, p.model_version, p.benchmark_version, p.verification_run_id) == (
        "5Fminer", "m-7", "bench-3", "vr-fixed"
    )


def test_every_finding_gets_a_verdict_with_all_checks():
    verdict = VerificationEngine().verify_response(_trace(), make_response([make_finding()]))
    assert len(verdict.findings) == 1
    check_ids = [c.check_id for c in verdict.findings[0].checks]
    assert len(check_ids) == len(set(check_ids)) == len(VerificationEngine().checks)


def test_duplicate_findings_lower_aggregate_score():
    engine = VerificationEngine()
    single = engine.verify_response(_trace(), make_response([make_finding("f1")]))
    duplicated = engine.verify_response(_trace(), make_response([make_finding("f1"), make_finding("f2")]))
    assert duplicated.score < single.score


def test_response_with_no_findings_is_unsupported():
    verdict = VerificationEngine().verify_response(_trace(), make_response([]))
    assert verdict.verdict == "unsupported"
    assert verdict.score == 0.0


def test_api_verify_roundtrip():
    client = _client()
    payload = {"trace": _trace().model_dump(mode="json"), "response": make_response([make_finding()]).model_dump(mode="json")}
    body = json.dumps(payload).encode()
    response = client.post(
        "/api/v1/verify", content=body, headers=_signed_headers("POST", "/api/v1/verify", body)
    )
    assert response.status_code == 200, response.text
    decoded = response.json()
    assert decoded["verdict"]["response_id"] == "resp-1"
    assert decoded["verdict"]["verification_schema_version"] == VERIFICATION_SCHEMA_VERSION
    assert "provenance" in decoded["verdict"]


def test_api_health_and_checks():
    client = _client()
    assert client.get("/health").json()["status"] == "ok"
    checks = client.get(
        "/api/v1/checks", headers=_signed_headers("GET", "/api/v1/checks", b"")
    ).json()
    assert {"event_reference", "duplicate_finding", "classification_consistency"} <= {c["id"] for c in checks}


def test_api_requires_internal_auth():
    client = _client()
    assert client.get("/api/v1/checks").status_code == 401
    assert client.post("/api/v1/verify", json={}).status_code == 401


def test_api_rejects_malformed_request():
    client = _client()
    body = json.dumps({"trace": {}}).encode()
    response = client.post(
        "/api/v1/verify", content=body, headers=_signed_headers("POST", "/api/v1/verify", body)
    )
    assert response.status_code == 422


def test_engine_verdict_matches_core_on_fabricated_refs():
    """Canonical equivalence: engine status/score == core verify_response."""
    trace = _trace()
    response = make_response([make_finding(evidence=[{"event_id": "evt-fabricated", "relationship": "observed", "supporting": True}])])
    core = core_verify_response(response.model_copy(deep=True), trace)
    verdict = VerificationEngine().verify_response(trace, response)
    assert verdict.findings[0].status == core.findings[0].status
    assert verdict.findings[0].score == round(core.findings[0].credit, 4)
    assert verdict.score == round(core.score, 4)


def test_openapi_documents_verify_endpoint():
    schema = create_app(shared_secret=_SECRET).openapi()
    assert "/api/v1/verify" in schema["paths"]
    assert "VerifyResponse" in schema["components"]["schemas"]
