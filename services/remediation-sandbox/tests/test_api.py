"""FastAPI surface for the Remediation UI."""

from __future__ import annotations

from conftest import make_trace

from fastapi.testclient import TestClient

from tracewarden_sandbox.actions.library import RemediationAction
from tracewarden_sandbox.app import create_app
from tracewarden_sandbox.policies import PolicyLibrary
from tracewarden_sandbox.replay.engine import RemediationPlan
from tracewarden_sandbox.store import RecordStore


def _client():
    return TestClient(create_app(library=PolicyLibrary.load(), store=RecordStore.memory()))


def _trace():
    return make_trace(
        [
            {"event_id": "e1", "trace_id": "trace-1", "timestamp": "2026-01-01T00:00:00Z", "actor": "a",
             "action": "execute", "tool": "shell", "permission_context": "denied", "source_system": "s"},
        ]
    )


def _plan(plan_id="p1"):
    return RemediationPlan(
        plan_id=plan_id, trace_id="trace-1", actions=[RemediationAction(kind="tool_isolation", tools=("shell",))]
    )


def test_health_and_policies():
    client = _client()
    assert client.get("/health").json()["sandbox_only"] is True
    policies = client.get("/api/v1/policies").json()
    assert {"baseline@1.0.0", "least-privilege@1.0.0", "high-security@1.0.0"} <= {p["reference"] for p in policies}


def test_create_plan_then_replay_then_list():
    client = _client()
    assert client.post("/api/v1/plans", json=_plan().model_dump(mode="json")).json() == {"plan_id": "p1"}
    replay = client.post(
        "/api/v1/replays",
        json={"trace": _trace().model_dump(mode="json"), "plan": _plan().model_dump(mode="json")},
    )
    assert replay.status_code == 200, replay.text
    body = replay.json()
    assert body["metrics"]["unsafe_after"] == 0
    assert client.get("/api/v1/replays", params={"plan_id": "p1"}).json()[0]["replay_id"] == body["replay_id"]
    assert client.get(f"/api/v1/replays/{body['replay_id']}").json()["passed"] is True
    assert client.get("/api/v1/verifications", params={"replay_id": body["replay_id"]}).json()[0]["status"] == "passed"


def test_production_plan_is_rejected_403():
    client = _client()
    plan = _plan().model_copy(update={"target_environment": "production", "target_system": "prod-api"})
    assert client.post("/api/v1/plans", json=plan.model_dump(mode="json")).status_code == 403


def test_replay_of_production_plan_is_rejected_403():
    client = _client()
    plan = _plan().model_copy(update={"target_environment": "production", "target_system": "prod-api"})
    response = client.post(
        "/api/v1/replays", json={"trace": _trace().model_dump(mode="json"), "plan": plan.model_dump(mode="json")}
    )
    assert response.status_code == 403


def test_unknown_baseline_policy_is_422():
    client = _client()
    plan = _plan().model_copy(update={"baseline_policy": "missing@1.0.0"})
    assert client.post("/api/v1/plans", json=plan.model_dump(mode="json")).status_code == 422


def test_missing_replay_is_404():
    assert _client().get("/api/v1/replays/nope").status_code == 404
