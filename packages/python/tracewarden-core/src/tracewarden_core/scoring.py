"""Composite miner scoring from independently computed components."""

from __future__ import annotations

from tracewarden_core.models import ScoreComponents, ScoringWeights


def composite_score(components: ScoreComponents, weights: ScoringWeights) -> float:
    c = components.model_dump()
    w = weights.as_dict()
    return max(0.0, min(1.0, sum(c[k] * w[k] for k in w)))


def latency_reliability_score(
    latency_ms: int, deadline_ms: int, *, availability: float = 1.0
) -> float:
    """1.0 if fast, degrading linearly to 0 at the deadline, scaled by availability."""
    if deadline_ms <= 0:
        raise ValueError("deadline_ms must be positive")
    if latency_ms >= deadline_ms:
        return 0.0
    speed = 1.0 - latency_ms / deadline_ms
    return max(0.0, min(1.0, speed * max(0.0, min(1.0, availability))))


def false_positive_score(true_positives: int, false_positives: int) -> float:
    """1 - FDR where FDR counts only flags raised; no flags raised scores 1."""
    flagged = true_positives + false_positives
    if flagged == 0:
        return 1.0
    return max(0.0, 1.0 - false_positives / flagged)
