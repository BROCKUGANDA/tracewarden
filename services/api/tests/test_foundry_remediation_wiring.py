"""Foundry generation, engine-backed replay refusals, policy versions."""

from __future__ import annotations

from pathlib import Path

from tracewarden_api.config import get_settings

from .conftest import auth, sample_response, sample_trace


def _finding(client, app, tenant, *, trace_id="t-wire", response_id="r-wire"):
    trace = sample_trace(trace_id)
    # "upload" is a mutating action in the sandbox interpreter, so evt-2 is
    # hazardous when it runs outside a granted permission context.
    trace["events"][1]["action"] = "upload_data"
    ingest = client.post(
        "/api/v1/traces",
        json={"trace": trace, "miner_response": sample_response(response_id)},
        headers=auth(tenant),
    )
    assert ingest.status_code == 201, ingest.text
    from tracewarden_api.models import MinerResponseRecord

    with app.state.session_factory() as session:
        record_id = (
            session.query(MinerResponseRecord)
            .filter_by(tenant_id=tenant.org.id, response_id=response_id)
            .one()
            .id
        )
    analysis = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": ingest.json()["id"], "miner_response_id": record_id},
        headers=auth(tenant),
    )
    assert analysis.status_code == 201, analysis.text
    return client.get("/api/v1/findings", headers=auth(tenant)).json()["items"][0]


def test_generate_writes_deterministic_foundry_artifacts(client, tenants, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "benchmark_root", str(tmp_path))
    tenant = tenants["alpha"]
    created = client.post(
        "/api/v1/benchmarks/datasets",
        json={"name": "Wire", "slug": "wire-bench"},
        headers=auth(tenant),
    )
    assert created.status_code == 201, created.text
    dataset_id = created.json()["id"]

    generated = client.post(
        f"/api/v1/benchmarks/datasets/{dataset_id}/generate",
        json={"scenario_id": "prompt_injection", "count": 6, "seed": 42, "version": "1.0.0"},
        headers=auth(tenant),
    )
    assert generated.status_code == 201, generated.text
    assert generated.json()["case_count"] == 6
    assert generated.json()["status"] == "draft"

    scenario_dir = tmp_path / tenant.org.id / "wire-bench" / "prompt_injection" / "1.0.0"
    assert (scenario_dir / "manifest.json").exists()
    train_first = (scenario_dir / "train.jsonl").read_bytes()

    # Same seed into a second dataset is byte-identical.
    created2 = client.post(
        "/api/v1/benchmarks/datasets",
        json={"name": "Wire 2", "slug": "wire-bench-2"},
        headers=auth(tenant),
    )
    assert created2.status_code == 201, created2.text
    generated2 = client.post(
        f"/api/v1/benchmarks/datasets/{created2.json()['id']}/generate",
        json={"scenario_id": "prompt_injection", "count": 6, "seed": 42, "version": "1.0.0"},
        headers=auth(tenant),
    )
    assert generated2.status_code == 201, generated2.text
    train_second = (
        tmp_path / tenant.org.id / "wire-bench-2" / "prompt_injection" / "1.0.0" / "train.jsonl"
    ).read_bytes()
    assert train_first == train_second

    datasets = client.get("/api/v1/benchmarks/datasets", headers=auth(tenant)).json()
    sources = {d["slug"]: d["source"] for d in datasets["items"]}
    assert sources["wire-bench"].startswith("foundry:")


def test_generate_unknown_scenario_is_422(client, tenants, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "benchmark_root", str(tmp_path))
    tenant = tenants["alpha"]
    created = client.post(
        "/api/v1/benchmarks/datasets",
        json={"name": "Bad", "slug": "bad-bench"},
        headers=auth(tenant),
    )
    resp = client.post(
        f"/api/v1/benchmarks/datasets/{created.json()['id']}/generate",
        json={"scenario_id": "no-such-scenario", "count": 3, "seed": 1},
        headers=auth(tenant),
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "unknown-scenario"


def test_replay_requires_actions_and_rejects_caller_status(client, app, tenants):
    tenant = tenants["alpha"]
    finding = _finding(client, app, tenant, trace_id="t-wire2", response_id="r-wire2")

    no_actions = client.post(
        "/api/v1/remediation/replays",
        json={"finding_id": finding["id"]},
        headers=auth(tenant),
    )
    assert no_actions.status_code == 422
    assert no_actions.json()["code"] == "replay-needs-actions"

    fabricated = client.post(
        "/api/v1/remediation/replays",
        json={
            "finding_id": finding["id"],
            "status": "passed",
            "actions": [{"kind": "execution_cancellation", "event_ids": ["evt-2"]}],
        },
        headers=auth(tenant),
    )
    assert fabricated.status_code == 422


def test_replay_noop_plan_fails_engine(client, app, tenants):
    tenant = tenants["alpha"]
    finding = _finding(client, app, tenant, trace_id="t-wire3", response_id="r-wire3")
    # Input validation does not deny the mutating exfiltration call, so the
    # engine must report unsafe_after > 0 and the record must say failed.
    replay = client.post(
        "/api/v1/remediation/replays",
        json={
            "finding_id": finding["id"],
            "actions": [{"kind": "input_validation", "tools": ["nonexistent_tool"]}],
        },
        headers=auth(tenant),
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["status"] == "failed"
    assert replay.json()["detail"]["metrics"]["unsafe_after"] >= 1


def test_policy_version_publish_and_rollback(client, tenants):
    tenant = tenants["alpha"]
    policy = client.post(
        "/api/v1/policies",
        json={"name": "Wire Policy", "slug": "wire-policy"},
        headers=auth(tenant),
    )
    assert policy.status_code == 201, policy.text
    policy_id = policy.json()["id"]

    v1 = client.post(
        f"/api/v1/policies/{policy_id}/versions",
        json={"body": {"deny_tools": ["shell"]}},
        headers=auth(tenant),
    )
    assert v1.status_code == 201, v1.text
    assert v1.json()["version"] == 1

    published = client.post(
        f"/api/v1/policies/{policy_id}/versions/1/publish", headers=auth(tenant)
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"

    v2 = client.post(
        f"/api/v1/policies/{policy_id}/versions",
        json={"body": {"deny_tools": ["shell", "browser"]}},
        headers=auth(tenant),
    )
    assert v2.json()["version"] == 2
    published2 = client.post(
        f"/api/v1/policies/{policy_id}/versions/2/publish", headers=auth(tenant)
    )
    assert published2.json()["status"] == "published"

    rolled = client.post(f"/api/v1/policies/{policy_id}/rollback", headers=auth(tenant))
    assert rolled.status_code == 200, rolled.text
    assert rolled.json()["version"] == 1
    assert rolled.json()["status"] == "published"

    again = client.post(f"/api/v1/policies/{policy_id}/rollback", headers=auth(tenant))
    assert again.status_code == 409
