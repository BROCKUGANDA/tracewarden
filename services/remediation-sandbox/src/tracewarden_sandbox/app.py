"""FastAPI application for the remediation sandbox."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict
from tracewarden_core.models import Trace

from tracewarden_sandbox.actions.guardrail import ProductionTargetError, assert_not_production
from tracewarden_sandbox.policies import PolicyLibrary, PolicyNotFound
from tracewarden_sandbox.replay.engine import RemediationPlan, ReplayEngine, ReplayResult
from tracewarden_sandbox.store import RecordStore


class ReplayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace: Trace
    plan: RemediationPlan
    persist: bool = True


def create_app(
    *, library: PolicyLibrary | None = None, store: RecordStore | None = None, engine: ReplayEngine | None = None
) -> FastAPI:
    library = library or PolicyLibrary.load()
    store = store or RecordStore.memory()
    engine = engine or ReplayEngine(library)
    app = FastAPI(
        title="TRACEWARDEN Remediation Sandbox",
        version="0.1.0",
        description="Isolated before/after replay of proposed remediations. Never targets production.",
    )

    @app.get("/health", tags=["meta"])
    def health() -> dict[str, object]:
        return {"status": "ok", "policies": len(library), "sandbox_only": True}

    @app.get("/api/v1/policies", tags=["policies"])
    def list_policies() -> list[dict[str, object]]:
        out = []
        for key in sorted(getattr(library, "_policies", {})):
            policy = library.get(*key.split("@", 1))
            out.append({"reference": key, "description": policy.description, "rules": len(policy.rules)})
        return out

    @app.post("/api/v1/plans", tags=["plans"])
    def create_plan(plan: RemediationPlan) -> dict[str, object]:
        try:
            assert_not_production(plan.target_environment, plan.target_system)
            library.resolve_reference(plan.baseline_policy)
        except ProductionTargetError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except PolicyNotFound as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        store.save_plan(plan)
        return {"plan_id": plan.plan_id}

    @app.get("/api/v1/plans", tags=["plans"])
    def list_plans(trace_id: str | None = None) -> list[dict[str, object]]:
        return store.list_plans(trace_id)

    @app.post("/api/v1/replays", response_model=ReplayResult, tags=["replays"])
    def run_replay(request: ReplayRequest) -> ReplayResult:
        try:
            result = engine.replay(request.trace, request.plan)
        except ProductionTargetError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except PolicyNotFound as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if request.persist:
            store.save_plan(request.plan)
            store.save_replay(result)
            store.save_verification(
                f"vf-{result.replay_id}",
                status="passed" if result.passed else "failed",
                payload=result.model_dump(mode="json"),
                replay_id=result.replay_id,
                plan_id=result.plan_id,
            )
        return result

    @app.get("/api/v1/replays", tags=["replays"])
    def list_replays(plan_id: str | None = None) -> list[dict[str, object]]:
        return store.list_replays(plan_id)

    @app.get("/api/v1/replays/{replay_id}", tags=["replays"])
    def get_replay(replay_id: str) -> dict[str, object]:
        record = store.get_replay(replay_id)
        if record is None:
            raise HTTPException(status_code=404, detail="replay not found")
        return record

    @app.get("/api/v1/verifications", tags=["replays"])
    def list_verifications(replay_id: str | None = None) -> list[dict[str, object]]:
        return store.list_verifications(replay_id)

    return app


app = create_app()
