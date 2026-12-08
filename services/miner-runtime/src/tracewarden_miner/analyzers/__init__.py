"""Pluggable analyzers. Register new implementations here."""

from tracewarden_miner.analyzers.base import (
    AnalysisContext,
    AnalysisResult,
    Analyzer,
)
from tracewarden_miner.analyzers.noisy import NoiseProfile, NoisyAnalyzer
from tracewarden_miner.analyzers.rules import RuleBasedAnalyzer
from tracewarden_miner.analyzers.strict import StrictAnalyzer

ANALYZERS: dict[str, type] = {
    "rule-based": RuleBasedAnalyzer,
    "strict": StrictAnalyzer,
}


def get_analyzer(name: str) -> Analyzer:
    try:
        cls = ANALYZERS[name]
    except KeyError as exc:
        raise KeyError(f"unknown analyzer {name!r}; available: {sorted(ANALYZERS)}") from exc
    return cls()


__all__ = [
    "ANALYZERS",
    "AnalysisContext",
    "AnalysisResult",
    "Analyzer",
    "NoiseProfile",
    "NoisyAnalyzer",
    "RuleBasedAnalyzer",
    "StrictAnalyzer",
    "get_analyzer",
]
