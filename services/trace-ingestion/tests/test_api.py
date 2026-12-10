"""End-to-end API tests: valid trace -> normalized -> stored artifact with
verifiable hash; status endpoint; resumable/interrupted uploads; OpenAPI."""

from __future__ import annotations

import gzip
import hashlib
import json

from tracewarden_ingestion.codes import IngestionErrorCode

from .conftest import event, structured_payload


def test_valid_trace_flows_to_stored_artifact(client, storage):
    payload = structured_payload(
        event("e1"),
        event("e2", parent_event_id="e1", action="model.invoke"),
        trace_id="trace-e2e",
    )
    resp = client.post("/api/v1/traces", json=payload)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["trace_id"] == "trace-e2e"
    assert body["status"] == "accepted"
    assert body["event_count"] == 2

    artifact_info = body["artifact"]
    data = storage.get(artifact_info["key"])
    assert len(data) == artifact_info["size"]
    assert hashlib.sha256(data).hexdigest() == artifact_info["sha256"]

    artifact = json.loads(data)
    assert artifact["trace"]["trace_id"] == "trace-e2e"
    assert [e["event_id"] for e in artifact["events"]] == ["e1", "e2"]
    assert artifact["integrity"]["event_id_map"]["e2"]["original_parent_id"] == "e1"

    # Status endpoint returns the same artifact reference.
    status = client.get("/api/v1/traces/trace-e2e")
    assert status.status_code == 200
    assert status.json()["artifact"]["sha256"] == artifact_info["sha256"]


def test_status_unknown_trace(client):
    resp = client.get("/api/v1/traces/nope")
    assert resp.status_code == 404
    assert resp.json()["code"] == IngestionErrorCode.UPLOAD_NOT_FOUND.value


def test_envelope_submission(client):
    envelope = {
        "adapter": "otlp-json",
        "payload": {"resourceSpans": [{"scopeSpans": [{"spans": [{
            "traceId": "trace-env", "spanId": "span-1", "name": "op",
            "startTimeUnixNano": "1700000000000000000",
        }]}]}]},
        "trace_id": "trace-env",
        "source_system": "collector",
        "idempotency_key": "env-1",
    }
    first = client.post("/api/v1/traces", json=envelope)
    assert first.status_code == 201, first.text
    second = client.post("/api/v1/traces", json=envelope)
    assert second.headers["Idempotent-Replayed"] == "true"
    assert second.json()["submission_id"] == first.json()["submission_id"]
    assert first.json()["source_system"] == "collector"


def test_gzip_body(client):
    body = gzip.compress(json.dumps(structured_payload(event())).encode())
    resp = client.post(
        "/api/v1/traces", content=body,
        headers={"content-type": "application/json", "content-encoding": "gzip"},
    )
    assert resp.status_code == 201, resp.text


def test_rate_limit_headers_present(client):
    resp = client.post("/api/v1/traces", json=structured_payload(event()))
    assert resp.headers["RateLimit-Limit"] == "10000"
    assert int(resp.headers["RateLimit-Remaining"]) >= 0
    assert "RateLimit-Reset" in resp.headers


def test_tenant_scoped_artifact_paths(client, storage):
    client.post("/api/v1/traces", json=structured_payload(event()),
                headers={"X-Tenant-Id": "tenant-a"})
    keys = storage.list("tenant-a/")
    assert keys and all(k.startswith("tenant-a/") for k in keys)


def test_tenant_path_traversal_is_neutralized(client, storage):
    client.post("/api/v1/traces", json=structured_payload(event()),
                headers={"X-Tenant-Id": "../../etc"})
    keys = storage.list()
    assert keys
    assert all(".." not in k.split("/") for k in keys)


def test_openapi_documents_ingestion_api(client):
    schema = client.get("/openapi.json").json()
    assert "/api/v1/traces" in schema["paths"]
    assert "/api/v1/traces/{trace_id}" in schema["paths"]
    assert schema["info"]["title"].startswith("TRACEWARDEN")


def test_health_and_metrics(client):
    assert client.get("/health").json()["status"] == "ok"
    client.post("/api/v1/traces", json=structured_payload(event()))
    metrics = client.get("/metrics").text
    assert "tracewarden_ingestion_submissions_total" in metrics


def test_adapters_endpoint_lists_builtins(client):
    names = {a["name"] for a in client.get("/api/v1/adapters").json()["adapters"]}
    assert names == {"otlp-json", "structured-json", "agent-framework", "tool-permission"}


def test_failure_catalog_endpoint(client):
    codes = {f["code"] for f in client.get("/api/v1/failure-catalog").json()["failures"]}
    assert "TW-ING-104" in codes


# --- resumable uploads ----------------------------------------------------

def _payload_bytes():
    return json.dumps(structured_payload(
        event("e1"), event("e2", parent_event_id="e1")
    )).encode()


def test_resumable_upload_roundtrip(client):
    data = _payload_bytes()
    created = client.post(
        f"/api/v1/uploads?total_bytes={len(data)}&sha256={hashlib.sha256(data).hexdigest()}"
    ).json()
    upload_id = created["upload_id"]
    midpoint = len(data) // 2
    r1 = client.put(f"/api/v1/uploads/{upload_id}", content=data[:midpoint],
                    headers={"Content-Range": f"bytes 0-{midpoint - 1}/{len(data)}"})
    assert r1.json()["offset"] == midpoint
    # "Interrupted": status shows the offset, then resume from there.
    assert client.get(f"/api/v1/uploads/{upload_id}").json()["offset"] == midpoint
    r2 = client.put(f"/api/v1/uploads/{upload_id}", content=data[midpoint:],
                    headers={"Content-Range": f"bytes {midpoint}-{len(data) - 1}/{len(data)}"})
    assert r2.json()["offset"] == len(data)
    done = client.post(f"/api/v1/uploads/{upload_id}/complete")
    assert done.status_code == 201, done.text
    assert done.json()["event_count"] == 2


def test_interrupted_upload_leaves_no_orphan_after_abort(client, storage):
    data = _payload_bytes()
    upload_id = client.post(f"/api/v1/uploads?total_bytes={len(data)}").json()["upload_id"]
    client.put(f"/api/v1/uploads/{upload_id}", content=data[:10])
    assert storage.list("default/_uploads/")
    client.delete(f"/api/v1/uploads/{upload_id}")
    assert storage.list("default/_uploads/") == []


def test_expired_upload_is_swept(client, storage):
    manager = client.app.state.uploads
    session = manager.create("default")
    client.put(f"/api/v1/uploads/{session.upload_id}", content=b"abc")
    session.expires_at = 0
    assert manager.sweep_expired() == 1
    assert storage.list("default/_uploads/") == []


def test_failed_complete_cleans_staging(client, storage):
    data = b"{not json"
    upload_id = client.post(f"/api/v1/uploads?total_bytes={len(data)}").json()["upload_id"]
    client.put(f"/api/v1/uploads/{upload_id}", content=data)
    resp = client.post(f"/api/v1/uploads/{upload_id}/complete")
    assert resp.json()["code"] == IngestionErrorCode.INVALID_JSON.value
    assert storage.list("default/_uploads/") == []


def test_completed_upload_is_not_replayable(client):
    data = _payload_bytes()
    upload_id = client.post(f"/api/v1/uploads?total_bytes={len(data)}").json()["upload_id"]
    client.put(f"/api/v1/uploads/{upload_id}", content=data)
    assert client.post(f"/api/v1/uploads/{upload_id}/complete").status_code == 201
    assert client.get(f"/api/v1/uploads/{upload_id}").json()["code"] == "TW-ING-011"


def test_oversized_chunk_rejected(client, settings):
    upload_id = client.post("/api/v1/uploads").json()["upload_id"]
    resp = client.put(f"/api/v1/uploads/{upload_id}",
                      content=b"x" * (settings.upload_chunk_bytes + 1))
    assert resp.status_code == 413


def test_trace_status_is_scoped_to_the_request_tenant(client):
    trace_id = "shared-trace-id"
    tenant_a = {"X-Tenant-Id": "tenant-a"}
    tenant_b = {"X-Tenant-Id": "tenant-b"}
    first = client.post(
        "/api/v1/traces",
        json=structured_payload(event("a-event"), trace_id=trace_id),
        headers=tenant_a,
    )
    second = client.post(
        "/api/v1/traces",
        json=structured_payload(event("b-event"), trace_id=trace_id),
        headers=tenant_b,
    )
    assert first.status_code == second.status_code == 201

    own = client.get(f"/api/v1/traces/{trace_id}", headers=tenant_a)
    foreign = client.get(f"/api/v1/traces/{trace_id}", headers={"X-Tenant-Id": "tenant-c"})

    assert own.status_code == 200
    assert own.json()["artifact"]["key"].startswith("tenant-a/")
    assert foreign.status_code == 404


def test_submission_status_is_scoped_to_the_request_tenant(client):
    response = client.post(
        "/api/v1/traces",
        json=structured_payload(event("private-event")),
        headers={"X-Tenant-Id": "tenant-a"},
    )
    submission_id = response.json()["submission_id"]

    own = client.get(
        f"/api/v1/submissions/{submission_id}",
        headers={"X-Tenant-Id": "tenant-a"},
    )
    foreign = client.get(
        f"/api/v1/submissions/{submission_id}",
        headers={"X-Tenant-Id": "tenant-b"},
    )

    assert own.status_code == 200
    assert foreign.status_code == 404


def test_upload_session_access_is_scoped_to_the_request_tenant(client):
    tenant_a = {"X-Tenant-Id": "tenant-a"}
    tenant_b = {"X-Tenant-Id": "tenant-b"}
    payload = structured_payload(event("upload-owner"), trace_id="tenant-upload")
    data = json.dumps(payload).encode("utf-8")
    created = client.post(
        f"/api/v1/uploads?total_bytes={len(data)}", headers=tenant_a
    )
    upload_id = created.json()["upload_id"]
    appended = client.put(f"/api/v1/uploads/{upload_id}", content=data, headers=tenant_a)
    assert appended.status_code == 200

    foreign_status = client.get(f"/api/v1/uploads/{upload_id}", headers=tenant_b)
    foreign_append = client.put(
        f"/api/v1/uploads/{upload_id}", content=b"foreign", headers=tenant_b
    )
    foreign_complete = client.post(
        f"/api/v1/uploads/{upload_id}/complete", headers=tenant_b
    )
    foreign_abort = client.delete(f"/api/v1/uploads/{upload_id}", headers=tenant_b)

    assert foreign_status.status_code == 404
    assert foreign_append.status_code == 404
    assert foreign_complete.status_code == 404
    assert foreign_abort.status_code == 404
    assert client.get(f"/api/v1/uploads/{upload_id}", headers=tenant_a).json()["offset"] == len(data)
    assert client.post(f"/api/v1/uploads/{upload_id}/complete", headers=tenant_a).status_code == 201


def test_gzip_expansion_is_rejected_at_the_decoded_limit(client, settings):
    settings.max_payload_bytes = 64
    compressed = gzip.compress(b"x" * 4096)

    response = client.post(
        "/api/v1/traces",
        content=compressed,
        headers={"Content-Type": "application/json", "Content-Encoding": "gzip"},
    )

    assert response.status_code == 413


def test_truncated_gzip_body_is_rejected(client):
    compressed = gzip.compress(b'{"trace_id":"truncated","events":[]}')[:-4]

    response = client.post(
        "/api/v1/traces",
        content=compressed,
        headers={"Content-Type": "application/json", "Content-Encoding": "gzip"},
    )

    assert response.status_code == 400
