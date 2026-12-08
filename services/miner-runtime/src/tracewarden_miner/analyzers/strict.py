"""StrictAnalyzer: high precision, low recall.

Only emits findings from rules that observed direct corroboration
(precision-2 rules) and with confidence raised above the base rate.
Trade-off: misses subtle attacks, almost never raises false positives.
"""

from __future__ import annotations

from tracewarden_core.models import Trace

from tracewarden_miner.analyzers.base import AnalysisContext, AnalysisResult
from tracewarden_miner.analyzers.rules import DEFAULT_RULES, Rule, RuleBasedAnalyzer


class StrictAnalyzer(RuleBasedAnalyzer):
    name = "strict"
    version = "1.0.0"

    STRICT_CONFIDENCE_FLOOR = 0.75

    def __init__(self, rules: tuple[Rule, ...] | None = None) -> None:
        super().__init__(rules if rules is not None else tuple(r for r in DEFAULT_RULES if r.precision >= 2))

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult:
        result = super().analyze(trace, context)
        kept = [f for f in result.findings if f.confidence >= self.STRICT_CONFIDENCE_FLOOR]
        if kept:
            verdict = "malicious" if max(f.severity.rank for f in kept) >= 2 else "inconclusive"
            confidence = max(f.confidence for f in kept)
        else:
            verdict = "benign" if len(trace.events) else "inconclusive"
            confidence = 0.55
        return AnalysisResult(
            findings=kept,
            notes=f"{self.name} {self.version}: kept {len(kept)}/{len(result.findings)}",
            verdict=verdict,
            confidence=round(confidence, 3),
            judged_categories=sorted({f.category for f in kept}),
        )
