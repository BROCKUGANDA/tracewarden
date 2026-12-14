"""Response validation and scoring.

Every component is computed independently from primitives in
``tracewarden-core``:

    detection          ground-truth category matching
    evidence           verify_response().score
    calibration        calibration_score over finding confidences
    false_positive     false_positive_score(TP, FP)
    remediation        RemediationEvaluator
    latency_reliability latency_reliability_score(latency, deadline)

Composite = composite_score(components, config.weights).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from pydantic import ValidationError
from tracewarden_core.calibration import calibration_score
from tracewarden_core.evidence import verify_response
from tracewarden_core.models import (
    MinerResponse,
    ScoreComponents,
    ScoringWeights,
    Trace,
)
from tracewarden_core.scoring import (
    composite_score,
    false_positive_score,
    latency_reliability_score,
)

from tracewarden_validator.challenge import GroundTruth, IssuedChallenge
from tracewarden_validator.dispatch import DispatchOutcome
from tracewarden_validator.records import MinerEvaluationRecord
from tracewarden_validator.remediation import RemediationEvaluator
from tracewarden_validator.taxonomy import is_threat_category


@dataclass(frozen=True)
class Evaluation:
    valid: bool
    record: MinerEvaluationRecord | None = None
    error: str | None = None


def parse_response(outcome: DispatchOutcome, challenge_id: str) -> tuple[MinerResponse | None, str | None]:
    """Schema-validate a miner's raw response and check it answers this challenge."""
    if not outcome.ok or outcome.body is None:
        return None, outcome.error or "no response"
    try:
        payload = json.loads(outcome.body)
    except json.JSONDecodeError:
        return None, "response is not valid JSON"
    if not isinstance(payload, dict):
        return None, "response is not a JSON object"
    try:
        response = MinerResponse.model_validate(payload)
    except ValidationError as exc:
        return None, f"schema: {exc.error_count()} issue(s): {exc.errors()[0]['msg']}"
    if response.challenge_id != challenge_id:
        return None, f"challenge_id mismatch: answered {response.challenge_id!r}"
    return response, None


def detection_score(response: MinerResponse, gt: GroundTruth) -> float:
    """Recall of ground-truth categories for malicious cases; verdict accuracy for benign."""
    if not gt.malicious:
        # Any threat finding on a benign trace is a false positive, scored elsewhere;
        # detection here measures whether the miner kept its verdict honest.
        return 1.0 if response.verdict == "benign" else 0.0
    if response.verdict != "malicious":
        return 0.0
    found = {f.category for f in response.findings}
    matched = len(found & gt.categories)
    return matched / len(gt.categories)


def false_positive_component(response: MinerResponse, gt: GroundTruth) -> float:
    categories = {f.category for f in response.findings if is_threat_category(f.category)}
    if gt.malicious:
        tp = len(categories & gt.categories)
        fp = len(categories - gt.categories)
    else:
        tp, fp = 0, len(categories)
    return false_positive_score(tp, fp)


def calibration_component(response: MinerResponse, gt: GroundTruth) -> float:
    confidences: list[float] = []
    outcomes: list[bool] = []
    for finding in response.findings:
        confidences.append(finding.confidence)
        outcomes.append(finding.category in gt.categories)
    verdict_correct = (response.verdict == "malicious") == gt.malicious
    confidences.append(response.overall_confidence)
    outcomes.append(verdict_correct)
    return calibration_score(confidences, outcomes)


FABRICATED_REF_FLAG = "fabricated_event_ref"
DUPLICATE_RESPONSE_FLAG = "duplicate_response_across_rotations"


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


@dataclass
class SeenResponses:
    """Per-miner fingerprints observed in earlier rotations."""

    _by_miner: dict[str, dict[str, str]] = field(default_factory=dict)  # hotkey -> fingerprint -> rotation

    def is_duplicate_from_other_rotation(self, hotkey: str, fingerprint: str, rotation_id: str) -> bool:
        prior = self._by_miner.get(hotkey, {}).get(fingerprint)
        return prior is not None and prior != rotation_id

    def record(self, hotkey: str, fingerprint: str, rotation_id: str) -> None:
        # Last-seen rotation wins: replaying within one rotation is not
        # suspicious, only reappearing after the challenge set changed.
        self._by_miner.setdefault(hotkey, {})[fingerprint] = rotation_id


def detect_suspicion(
    response: MinerResponse,
    trace: Trace,
    *,
    rotation_id: str,
    seen: SeenResponses,
) -> tuple[str, ...]:
    flags: list[str] = []
    ids = trace.event_ids()
    if any(ref.event_id not in ids for f in response.findings for ref in f.evidence):
        flags.append(FABRICATED_REF_FLAG)
    fingerprint = response_fingerprint(response)
    if seen.is_duplicate_from_other_rotation(response.miner_hotkey, fingerprint, rotation_id):
        flags.append(DUPLICATE_RESPONSE_FLAG)
    seen.record(response.miner_hotkey, fingerprint, rotation_id)
    return tuple(flags)


class ResponseEvaluator:
    def __init__(
        self,
        weights: ScoringWeights,
        remediation: RemediationEvaluator,
        *,
        scoring_version: str,
        benchmark_version: str,
        seen: SeenResponses | None = None,
        suspicion_penalty: float = 0.5,
    ) -> None:
        self.weights = weights
        self.remediation = remediation
        self.scoring_version = scoring_version
        self.benchmark_version = benchmark_version
        self.seen = seen or SeenResponses()
        self.suspicion_penalty = suspicion_penalty

    def evaluate(self, issued: IssuedChallenge, outcome: DispatchOutcome) -> Evaluation:
        response, error = parse_response(outcome, issued.challenge_id)
        if response is None:
            return Evaluation(valid=False, error=error)

        case = issued.case
        gt = case.ground_truth
        trace = case.trace

        verification = verify_response(response, trace)
        flags = detect_suspicion(
            response, trace, rotation_id=issued.rotation_id, seen=self.seen
        )

        components = ScoreComponents(
            detection=detection_score(response, gt),
            evidence=verification.score,
            remediation=self.remediation.evaluate(
                trace,
                response.findings,
                gt.required_actions,
                malicious=gt.malicious,
            ).score,
            calibration=calibration_component(response, gt),
            false_positive=false_positive_component(response, gt),
            latency_reliability=latency_reliability_score(
                outcome.latency_ms, issued.deadline_ms, availability=1.0
            ),
        )
        composite = composite_score(components, self.weights)
        if flags:
            composite *= self.suspicion_penalty

        evidence_detail = tuple(
            {
                "finding_id": fv.finding_id,
                "stage": fv.stage.value,
                "status": fv.status.value,
                "valid_refs": fv.valid_refs,
                "missing_refs": list(fv.missing_refs),
                "contradictory_refs": list(fv.contradictory_refs),
                "reasons": list(fv.reasons),
            }
            for fv in verification.findings
        )

        record = MinerEvaluationRecord(
            evaluation_id=f"eval-{uuid.uuid4().hex[:20]}",
            challenge_id=issued.challenge_id,
            response_id=response.response_id,
            miner_hotkey=response.miner_hotkey,
            benchmark_version=self.benchmark_version,
            scoring_version=self.scoring_version,
            components=components,
            composite=round(composite, 6),
            evaluated_at=datetime.now(timezone.utc),
            suspicion_flags=flags,
            evidence=evidence_detail,
        )
        return Evaluation(valid=True, record=record)
