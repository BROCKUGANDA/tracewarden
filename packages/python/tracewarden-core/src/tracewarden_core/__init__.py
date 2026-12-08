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
from tracewarden_core.evidence import EvidenceVerification, verify_response
from tracewarden_core.scoring import composite_score
from tracewarden_core.weights import normalize_weights

__all__ = [
    "EvidenceRef",
    "Finding",
    "MinerResponse",
    "ScoreComponents",
    "ScoringWeights",
    "Severity",
    "Trace",
    "composite_score",
    "VerificationStatus",
    "Verdict",
    "EvidenceVerification",
    "verify_response",
    "composite_score",
    "score_response",
    "expected_calibration_error",
    "brier_score",
    "normalize_weights",
]
