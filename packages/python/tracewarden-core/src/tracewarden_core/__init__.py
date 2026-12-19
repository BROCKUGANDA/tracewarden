"""TRACEWARDEN core: shared domain models and analysis primitives."""

from tracewarden_core.models import (
    EvidenceRef,
    Finding,
    MinerResponse,
    ScoreComponents,
    ScoringWeights,
    Severity,
    Trace,
    TraceEvent,
    VerificationStatus,
    Verdict,
)
from tracewarden_core.evidence import CHECKS_VERSION, EvidenceVerification, verify_response
from tracewarden_core.scoring import (
    calibration_component,
    composite_score,
    detection_score,
    false_positive_component,
    false_positive_score,
    has_fabricated_refs,
    latency_reliability_score,
    response_fingerprint,
)
from tracewarden_core.weights import normalize_weights

__all__ = [
    "EvidenceRef",
    "Finding",
    "MinerResponse",
    "ScoreComponents",
    "ScoringWeights",
    "Severity",
    "Trace",
    "TraceEvent",
    "composite_score",
    "VerificationStatus",
    "Verdict",
    "CHECKS_VERSION",
    "EvidenceVerification",
    "verify_response",
    "composite_score",
    "detection_score",
    "calibration_component",
    "false_positive_component",
    "false_positive_score",
    "has_fabricated_refs",
    "latency_reliability_score",
    "response_fingerprint",
    "score_response",
    "expected_calibration_error",
    "brier_score",
    "normalize_weights",
]
