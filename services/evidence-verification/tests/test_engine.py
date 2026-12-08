"""Engine aggregation and API surface."""

from __future__ import annotations

from conftest import make_event, make_finding, make_response, make_trace
from fastapi.testclient import TestClient

from tracewarden_evidence.app import create_app
from tracewarden_evidence.engine import VerificationEngine
from tracewarden_evidence.verdicts import CHECKS_VERSION, VERIFICATION_SCHEMA_VERSION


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
    client = TestClient(create_app())
    payload = {"trace": _trace().model_dump(mode="json"), "response": make_response([make_finding()]).model_dump(mode="json")}
    response = client.post("/api/v1/verify", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["verdict"]["response_id"] == "resp-1"
    assert body["verdict"]["verification_schema_version"] == VERIFICATION_SCHEMA_VERSION
    assert "provenance" in body["verdict"]


def test_api_health_and_checks():
    client = TestClient(create_app())
    assert client.get("/health").json()["status"] == "ok"
    checks = client.get("/api/v1/checks").json()
    assert {"event_reference", "duplicate_finding", "classification_consistency"} <= {c["id"] for c in checks}


def test_api_rejects_malformed_request():
    client = TestClient(create_app())
    assert client.post("/api/v1/verify", json={"trace": {}}).status_code == 422


def test_openapi_documents_verify_endpoint():
    schema = create_app().openapi()
    assert "/api/v1/verify" in schema["paths"]
    assert "VerifyRequest" in schema["components"]["schemas"]
