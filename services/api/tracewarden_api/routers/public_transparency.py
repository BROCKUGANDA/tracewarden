"""Public transparency metrics (unauthenticated, cached, rate-limited upstream).

Every metric carries its value, sample size, window, source table, and
observation time. Missing data is reported as ``null`` with ``n=0`` —
never as a fabricated zero score. Aggregates are platform-wide by design:
this is the public methodology surface, and it exposes counts/means only,
never tenant records.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from tracewarden_core.evidence import CHECKS_VERSION
from tracewarden_core.models import ScoringWeights

from tracewarden_api.deps import get_db
from tracewarden_api.models import (
    BenchmarkVersion,
    EvaluationResult,
    FindingRecord,
    MinerIdentity,
)

router = APIRouter(prefix="/public", tags=["public"])

_CACHE_TTL_S = 300.0
_cache: dict[str, Any] = {"expires": 0.0, "payload": None}

_LIMITATIONS = [
    "Scores are computed over recorded evaluations only; traces never submitted for analysis are not represented.",
    "API-side composites use evidence_only scoring (no ground truth); full six-component scores exist only in validator evaluations.",
    "Benchmark scenarios are synthetic foundry generations, not customer traces.",
    "Miner counts reflect identities registered in this deployment, not the full Bittensor metagraph.",
]


class MetricOut(BaseModel):
    value: float | None
    n: int
    window: str
    source: str
    observed_at: str


class TransparencyOut(BaseModel):
    generated_at: str
    checks_version: str
    benchmark_version: str
    scoring_weights: dict[str, float]
    limitations: list[str]
    metrics: dict[str, MetricOut]


def _metric(
    value: float | None, *, n: int, window: str, source: str, observed_at: datetime
) -> MetricOut:
    return MetricOut(
        value=None if n == 0 else value,
        n=n,
        window=window,
        source=source,
        observed_at=observed_at.isoformat(),
    )


def _compute(session: Session) -> TransparencyOut:
    now = datetime.now(UTC)
    metrics: dict[str, MetricOut] = {}

    for label, days in (("7d", 7), ("30d", 30)):
        cutoff = now - timedelta(days=days)
        count, mean_evidence, mean_composite = session.execute(
            select(
                func.count(EvaluationResult.id),
                func.avg(EvaluationResult.evidence_score),
                func.avg(EvaluationResult.composite),
            ).where(EvaluationResult.created_at >= cutoff)
        ).one()
        metrics[f"evaluations_{label}"] = _metric(
            float(count or 0), n=int(count or 0), window=label,
            source="evaluation_results", observed_at=now,
        )
        metrics[f"mean_evidence_score_{label}"] = _metric(
            float(mean_evidence) if mean_evidence is not None else None,
            n=int(count or 0), window=label, source="evaluation_results", observed_at=now,
        )
        metrics[f"mean_composite_{label}"] = _metric(
            float(mean_composite) if mean_composite is not None else None,
            n=int(count or 0), window=label, source="evaluation_results", observed_at=now,
        )

    verdict_rows = session.execute(
        select(FindingRecord.verification_status, func.count(FindingRecord.id))
        .group_by(FindingRecord.verification_status)
    ).all()
    total_findings = sum(int(c) for _s, c in verdict_rows)
    for status in ("verified", "partially_verified", "contradicted", "unsupported", "pending"):
        count = next((int(c) for s, c in verdict_rows if s == status), 0)
        metrics[f"findings_{status}"] = _metric(
            float(count) if total_findings else None,
            n=total_findings, window="all", source="findings", observed_at=now,
        )

    miner_count, latest_miner = session.execute(
        select(func.count(MinerIdentity.id), func.max(MinerIdentity.created_at))
    ).one()
    metrics["registered_miners"] = _metric(
        float(miner_count or 0), n=int(miner_count or 0), window="all",
        source="miner_identities", observed_at=latest_miner or now,
    )

    version_count, case_sum = session.execute(
        select(func.count(BenchmarkVersion.id), func.coalesce(func.sum(BenchmarkVersion.case_count), 0))
    ).one()
    metrics["benchmark_versions"] = _metric(
        float(version_count or 0), n=int(version_count or 0), window="all",
        source="benchmark_versions", observed_at=now,
    )
    metrics["benchmark_cases"] = _metric(
        float(case_sum or 0), n=int(version_count or 0), window="all",
        source="benchmark_versions.case_count", observed_at=now,
    )

    try:
        from foundry.schema import BENCHMARK_VERSION

        benchmark_version = BENCHMARK_VERSION
    except Exception:  # noqa: BLE001 — foundry is a path dep; fall back to the recorded label
        benchmark_version = "1.0.0"

    return TransparencyOut(
        generated_at=now.isoformat(),
        checks_version=CHECKS_VERSION,
        benchmark_version=benchmark_version,
        scoring_weights=ScoringWeights().as_dict(),
        limitations=list(_LIMITATIONS),
        metrics=metrics,
    )


@router.get("/transparency", response_model=TransparencyOut)
def transparency(session: Session = Depends(get_db)) -> TransparencyOut:
    cached = _cache.get("payload")
    if cached is not None and time.monotonic() < float(_cache.get("expires", 0.0)):
        return cached  # type: ignore[return-value]
    payload = _compute(session)
    _cache["payload"] = payload
    _cache["expires"] = time.monotonic() + _CACHE_TTL_S
    return payload
