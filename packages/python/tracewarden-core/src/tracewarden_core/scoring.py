"""Composite miner scoring from independently computed components."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection
from typing import Protocol

from tracewarden_core.calibration import calibration_score
from tracewarden_core.models import MinerResponse, ScoreComponents, ScoringWeights, Trace


class GroundTruthLike(Protocol):
    """Structural ground truth: a malicious flag plus expected categories.

    The validator's ``GroundTruth`` dataclass and any API-side case record
    both satisfy this shape; scoring never imports either.
    """

    malicious: bool
    categories: Collection[str]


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


def detection_score(response: MinerResponse, gt: GroundTruthLike) -> float:
    """Recall of ground-truth categories for malicious cases; verdict accuracy for benign."""
    if not gt.malicious:
        # Any threat finding on a benign trace is a false positive, scored elsewhere;
        # detection here measures whether the miner kept its verdict honest.
        return 1.0 if response.verdict == "benign" else 0.0
    if response.verdict != "malicious":
        return 0.0
    found = {f.category for f in response.findings}
    matched = len(found & set(gt.categories))
    return matched / len(gt.categories)


def false_positive_component(
    response: MinerResponse,
    gt: GroundTruthLike,
    *,
    threat_categories: Collection[str] | None = None,
) -> float:
    """Score false-positive control against ground truth.

    When ``threat_categories`` is given, only findings in that catalog count
    as threat claims (the validator's behaviour). Without it, every finding
    category is treated as a threat claim.
    """
    if threat_categories is None:
        categories = {f.category for f in response.findings}
    else:
        allowed = set(threat_categories)
        categories = {f.category for f in response.findings if f.category in allowed}
    gt_categories = set(gt.categories)
    if gt.malicious:
        tp = len(categories & gt_categories)
        fp = len(categories - gt_categories)
    else:
        tp, fp = 0, len(categories)
    return false_positive_score(tp, fp)


def calibration_component(response: MinerResponse, gt: GroundTruthLike) -> float:
    confidences: list[float] = []
    outcomes: list[bool] = []
    gt_categories = set(gt.categories)
    for finding in response.findings:
        confidences.append(finding.confidence)
        outcomes.append(finding.category in gt_categories)
    verdict_correct = (response.verdict == "malicious") == gt.malicious
    confidences.append(response.overall_confidence)
    outcomes.append(verdict_correct)
    return calibration_score(confidences, outcomes)


def response_fingerprint(response: MinerResponse) -> str:
    """Stable content hash: what a miner actually said, ignoring ids/timing."""
    material = json.dumps(
        {
            "verdict": response.verdict.value,
            "confidence": round(response.overall_confidence, 6),
            "findings": sorted(
                (
                    f.category,
                    f.severity.value,
                    round(f.confidence, 6),
                    tuple(sorted((r.event_id, r.relationship) for r in f.evidence)),
                )
                for f in response.findings
            ),
        },
        sort_keys=True,
    )
    return hashlib.sha256(material.encode()).hexdigest()


def has_fabricated_refs(response: MinerResponse, trace: Trace) -> bool:
    """True when any finding cites an event that does not exist in the trace."""
    ids = trace.event_ids()
    return any(ref.event_id not in ids for f in response.findings for ref in f.evidence)
