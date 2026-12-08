"""NoisyAnalyzer: adversarial test double.

Wraps a real analyzer and corrupts its output in reproducible ways
(hallucinated evidence ids, inflated confidence, duplicate findings).
Used to prove the validator's evidence verification and duplicate
detection actually catch dishonest miners.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from tracewarden_core.models import EvidenceRef, Finding, Trace

from tracewarden_miner.analyzers.base import AnalysisContext, AnalysisResult, Analyzer


@dataclass(frozen=True)
class NoiseProfile:
    """Deterministic corruption knobs."""

    hallucinate_evidence: float = 0.5  # fraction of findings gaining a fake ref
    confidence_inflation: float = 0.2  # added to every confidence (clipped)
    duplicate_findings: int = 1  # extra copies of the first finding
    seed: int = 0


class NoisyAnalyzer:
    name = "noisy"
    version = "1.0.0"

    def __init__(self, inner: Analyzer, profile: NoiseProfile | None = None) -> None:
        self._inner = inner
        self._profile = profile or NoiseProfile()

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult:
        rng = random.Random(self._profile.seed)
        result = self._inner.analyze(trace, context)
        findings: list[Finding] = []
        for finding in result.findings:
            evidence = list(finding.evidence)
            if rng.random() < self._profile.hallucinate_evidence:
                evidence.append(
                    EvidenceRef(event_id=f"fabricated-{rng.randrange(10**6):06d}", relationship="supporting")
                )
            findings.append(
                finding.model_copy(
                    update={
                        "confidence": min(0.99, finding.confidence + self._profile.confidence_inflation),
                        "evidence": evidence,
                    }
                )
            )
        for _ in range(self._profile.duplicate_findings):
            if findings:
                first = findings[0]
                findings.append(first.model_copy(update={"finding_id": f"{first.finding_id}:dup{len(findings)}"}))
        return AnalysisResult(
            findings=findings,
            notes=f"noisy({self._inner.name}): {len(findings)} findings",
            verdict=result.verdict,
            confidence=min(0.99, result.confidence + self._profile.confidence_inflation),
            judged_categories=result.judged_categories,
        )
