"""FastAPI application for the evidence verification service."""

from __future__ import annotations

from fastapi import FastAPI

from tracewarden_evidence.engine import VerificationEngine
from tracewarden_evidence.schemas import VerifyRequest, VerifyResponse
from tracewarden_evidence.verdicts import CHECKS_VERSION, VERIFICATION_SCHEMA_VERSION


def create_app(engine: VerificationEngine | None = None) -> FastAPI:
    engine = engine or VerificationEngine()
    app = FastAPI(
        title="TRACEWARDEN Evidence Verification",
        version="0.1.0",
        description=(
            "Versioned, multi-check verification of miner findings against a trace. "
            f"verification_schema_version={VERIFICATION_SCHEMA_VERSION}, checks_version={CHECKS_VERSION}."
        ),
    )

    @app.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "verification_schema_version": VERIFICATION_SCHEMA_VERSION,
            "checks_version": CHECKS_VERSION,
        }

    @app.get("/api/v1/checks", tags=["meta"])
    def list_checks() -> list[dict[str, object]]:
        return [
            {"id": c.id, "version": c.version, "description": c.description, "weight": c.weight}
            for c in engine.checks or []
        ]

    @app.post("/api/v1/verify", response_model=VerifyResponse, tags=["verification"])
    def verify(request: VerifyRequest) -> VerifyResponse:
        verdict = engine.verify_response(
            request.trace,
            request.response,
            run_id=request.run_id,
            model_version=request.model_version,
            benchmark_version=request.benchmark_version,
        )
        return VerifyResponse(verdict=verdict, checks_run=[c.id for c in engine.checks or []])

    return app


app = create_app()
