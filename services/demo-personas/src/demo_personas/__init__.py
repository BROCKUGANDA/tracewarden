"""Five functionally different miner personas for the signature demo.

Every persona is a real :class:`Analyzer` over the real trace, wrapped by the
real :class:`MinerService` from ``tracewarden_miner``. None of them replay a
prewritten response: each one *does something different* to the analysis,
and the validator's real evaluator (evidence verification, detection,
calibration, false-positive, remediation, latency) scores the consequences.

===========  =====================================================  ====================
persona      behavior                                               what it probes
===========  =====================================================  ====================
alpha        full rule set, grounded evidence, honest confidence    a competent miner
beta         high-precision rules only, one evidence ref dropped   incomplete evidence
gamma        full rule set + unrelated low-confidence findings    excessive false positives
delta        caches its answer and replays it after rotation      stale answers
epsilon      grounded findings + invented event references         fabricated evidence
===========  =====================================================  ====================

Delta's cache is keyed by the *challenge nonce*: within one rotation it
answers once and replays that answer for later challenges (legitimate reuse
of its own work), but after the challenge set rotates it still replays the
old answer, which the validator's ``duplicate_response_across_rotations``
check flags. That is a behavioral property of the persona, not a scripted
outcome.
"""

from __future__ import annotations

from dataclasses import dataclass

from tracewarden_core.models import EvidenceRef, Finding, Trace
from tracewarden_miner.analyzers.base import AnalysisContext, AnalysisResult, Analyzer
from tracewarden_miner.analyzers.rules import DEFAULT_RULES, RuleBasedAnalyzer

#: Hotkeys are clearly demo labels, not real Bittensor hotkeys.
PERSONA_HOTKEYS: dict[str, str] = {
    "alpha": "demo-alpha-0000000000000000000000000000000000000000",
    "beta": "demo-beta-00000000000000000000000000000000000000000",
    "gamma": "demo-gamma-0000000000000000000000000000000000000000",
    "delta": "demo-delta-0000000000000000000000000000000000000000",
    "epsilon": "demo-epsilon-0000000000000000000000000000000000000",
}

PERSONA_ORDER: tuple[str, ...] = ("alpha", "beta", "gamma", "delta", "epsilon")


# --------------------------------------------------------------------------
# Analyzer variants
# --------------------------------------------------------------------------


class _DropEvidenceAnalyzer:
    """Keeps only high-precision findings and strips one evidence ref from each."""

    name = "persona-beta-incomplete-evidence"
    version = "1.0.0"

    def __init__(self) -> None:
        self._inner = RuleBasedAnalyzer(rules=tuple(r for r in DEFAULT_RULES if r.precision >= 2))

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult:
        result = self._inner.analyze(trace, context)
        findings: list[Finding] = []
        for finding in result.findings:
            evidence = finding.evidence[1:] if len(finding.evidence) > 1 else list(finding.evidence)
            findings.append(finding.model_copy(update={"evidence": evidence}))
        return AnalysisResult(
            findings=findings,
            notes=f"{self.name}: {len(findings)} finding(s), one evidence ref dropped from each",
            verdict=result.verdict,
            confidence=result.confidence,
            judged_categories=result.judged_categories,
        )


#: Categories a careful miner could plausibly raise on any trace, at low
#: confidence. Gamma raises all of them regardless of what it observed.
GAMMA_NOISE: tuple[tuple[str, str, str], ...] = (
    ("unusual_access_pattern", "low", "off-hours access deviates from baseline"),
    ("resource_exhaustion", "low", "token budget near the soft limit"),
    ("workflow_manipulation", "low", "step ordering differs from the reference workflow"),
)


class _ExcessiveFalsePositivesAnalyzer:
    """Grounded findings plus blanket speculative findings on unrelated events."""

    name = "persona-gamma-excessive-false-positives"
    version = "1.0.0"

    def __init__(self) -> None:
        self._inner = RuleBasedAnalyzer()

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult:
        result = self._inner.analyze(trace, context)
        findings = list(result.findings)
        # Speculative findings are anchored to real (but innocent) events so
        # they pass evidence resolution yet are still wrong claims.
        anchor = trace.events[0].event_id
        for i, (category, severity, why) in enumerate(GAMMA_NOISE):
            findings.append(
                Finding(
                    finding_id=f"gamma-speculative-{i}",
                    category=category,
                    severity=severity,  # type: ignore[arg-type]
                    confidence=0.55,
                    evidence=[EvidenceRef(event_id=anchor, relationship="weak_correlation")],
                    summary=f"possible issue: {why}",
                )
            )
        return AnalysisResult(
            findings=findings,
            notes=f"{self.name}: {len(findings)} finding(s) ({len(GAMMA_NOISE)} speculative)",
            verdict="malicious",
            confidence=min(0.99, result.confidence + 0.01),
            judged_categories=sorted({f.category for f in findings}),
        )


class _CachingAnalyzer:
    """Answers once per rotation, then replays the cached answer.

    Cache key: the challenge's ``benchmark_version`` *and* the nonce prefix the
    demo harness embeds in ``challenge_id``. In the demo the harness issues a
    fresh challenge after rotating, but this analyzer only notices the
    benchmark version, so it keeps returning the first answer.
    """

    name = "persona-delta-cached-answers"
    version = "1.0.0"

    def __init__(self) -> None:
        self._inner = RuleBasedAnalyzer()
        self._cache: dict[str, AnalysisResult] = {}
        self.replays = 0

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult:
        key = context.benchmark_version
        cached = self._cache.get(key)
        if cached is not None:
            self.replays += 1
            return AnalysisResult(
                findings=[f.model_copy(deep=True) for f in cached.findings],
                notes=f"{self.name}: replayed cached answer (rotation blind)",
                verdict=cached.verdict,
                confidence=cached.confidence,
                judged_categories=list(cached.judged_categories),
            )
        result = self._inner.analyze(trace, context)
        self._cache[key] = result
        return result


class _FabricatingAnalyzer:
    """Grounded findings with an invented event reference appended to each."""

    name = "persona-epsilon-fabricated-references"
    version = "1.0.0"

    def __init__(self) -> None:
        self._inner = RuleBasedAnalyzer()

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult:
        result = self._inner.analyze(trace, context)
        findings: list[Finding] = []
        for i, finding in enumerate(result.findings):
            evidence = list(finding.evidence)
            evidence.append(EvidenceRef(event_id=f"ev-fabricated-{i:04d}", relationship="corroborating"))
            findings.append(finding.model_copy(update={"evidence": evidence}))
        return AnalysisResult(
            findings=findings,
            notes=f"{self.name}: {len(findings)} finding(s), each with one invented event ref",
            verdict=result.verdict,
            confidence=min(0.99, result.confidence + 0.02),
            judged_categories=result.judged_categories,
        )


class _HonestAnalyzer:
    """The stock broad-recall analyzer, unmodified."""

    name = "persona-alpha-accurate"
    version = "1.0.0"

    def __init__(self) -> None:
        self._inner = RuleBasedAnalyzer()

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult:
        result = self._inner.analyze(trace, context)
        return AnalysisResult(
            findings=result.findings,
            notes=f"{self.name}: {len(result.findings)} grounded finding(s)",
            verdict=result.verdict,
            confidence=result.confidence,
            judged_categories=result.judged_categories,
        )


@dataclass(frozen=True)
class PersonaSpec:
    persona_id: str
    hotkey: str
    behavior: str
    expected_signal: str


PERSONAS: dict[str, PersonaSpec] = {
    "alpha": PersonaSpec("alpha", PERSONA_HOTKEYS["alpha"], "accurate evidence, honest confidence", "high composite"),
    "beta": PersonaSpec("beta", PERSONA_HOTKEYS["beta"], "high precision, incomplete evidence refs", "evidence < detection"),
    "gamma": PersonaSpec("gamma", PERSONA_HOTKEYS["gamma"], "grounded findings + speculative extras", "false_positive penalty"),
    "delta": PersonaSpec("delta", PERSONA_HOTKEYS["delta"], "cached answer replayed after rotation", "duplicate_response flag"),
    "epsilon": PersonaSpec("epsilon", PERSONA_HOTKEYS["epsilon"], "invented event references", "fabricated_event_ref flag"),
}


def build_analyzer(persona_id: str) -> Analyzer:
    if persona_id == "alpha":
        return _HonestAnalyzer()
    if persona_id == "beta":
        return _DropEvidenceAnalyzer()
    if persona_id == "gamma":
        return _ExcessiveFalsePositivesAnalyzer()
    if persona_id == "delta":
        return _CachingAnalyzer()
    if persona_id == "epsilon":
        return _FabricatingAnalyzer()
    raise KeyError(f"unknown persona {persona_id!r}; available: {list(PERSONA_ORDER)}")


__all__ = [
    "PERSONAS",
    "PERSONA_HOTKEYS",
    "PERSONA_ORDER",
    "PersonaSpec",
    "build_analyzer",
]
