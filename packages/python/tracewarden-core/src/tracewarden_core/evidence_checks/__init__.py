"""Canonical detailed evidence checks (ported from the evidence service).

These 11 checks produce per-check diagnostics. ``tracewarden_core.evidence``
owns the canonical status/credit: it combines reference resolution with
these checks' hard-fail codes and weighted scores. The standalone evidence
service is a thin HTTP wrapper over this package.
"""

from tracewarden_core.evidence_checks.base import (
    Check,
    CheckContext,
    CheckIssue,
    CheckResult,
    IssueCode,
)
from tracewarden_core.evidence_checks.claims import (
    ClassificationConsistencyCheck,
    ConfidenceConsistencyCheck,
    ContradictoryEvidenceCheck,
    UnsupportedClaimCheck,
)
from tracewarden_core.evidence_checks.integrity import EventIntegrityCheck
from tracewarden_core.evidence_checks.references import (
    CausalChainCheck,
    EventReferenceCheck,
    EvidenceExistenceCheck,
    TimestampConsistencyCheck,
)
from tracewarden_core.evidence_checks.response import DuplicateFindingCheck, ProvenanceCheck

__all__ = [
    "Check",
    "CheckContext",
    "CheckIssue",
    "CheckResult",
    "IssueCode",
    "ClassificationConsistencyCheck",
    "ConfidenceConsistencyCheck",
    "ContradictoryEvidenceCheck",
    "UnsupportedClaimCheck",
    "EventIntegrityCheck",
    "CausalChainCheck",
    "EventReferenceCheck",
    "EvidenceExistenceCheck",
    "TimestampConsistencyCheck",
    "DuplicateFindingCheck",
    "ProvenanceCheck",
]


def default_checks() -> list[Check]:
    """The canonical 11-check set, in registration order."""
    return [
        EvidenceExistenceCheck(),
        EventIntegrityCheck(),
        EventReferenceCheck(),
        TimestampConsistencyCheck(),
        CausalChainCheck(),
        UnsupportedClaimCheck(),
        ClassificationConsistencyCheck(),
        ContradictoryEvidenceCheck(),
        ConfidenceConsistencyCheck(),
        DuplicateFindingCheck(),
        ProvenanceCheck(),
    ]
