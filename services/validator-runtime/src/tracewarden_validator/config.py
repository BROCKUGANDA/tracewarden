"""Validator configuration. Every tunable is explicit so a methodology
change is auditable; scoring weights come from config, never constants."""

from __future__ import annotations

from dataclasses import dataclass, field

from tracewarden_core.models import ScoringWeights

#: Bump when the scoring methodology changes; recorded on every evaluation.
SCORING_VERSION = "1.0.0"
#: Bump when the benchmark dataset changes; recorded on every evaluation.
BENCHMARK_VERSION = "1.0.0"


@dataclass(frozen=True)
class ValidatorConfig:
    netuid: int = 1
    validator_hotkey: str = "validator-local"
    benchmark_version: str = BENCHMARK_VERSION
    scoring_version: str = SCORING_VERSION

    #: Weights used to combine score components (must sum to 1).
    weights: ScoringWeights = field(default_factory=ScoringWeights)

    # Dispatch.
    max_concurrency: int = 8
    per_miner_timeout_s: float = 10.0
    challenge_deadline_ms: int = 5_000
    max_response_bytes: int = 2_000_000

    # Scoring.
    #: Confidence a miner earns for a correct benign verdict (no findings).
    benign_verdict_base_confidence: float = 0.7
    #: Penalty multiplier applied when a suspicious-pattern flag fires.
    suspicion_penalty: float = 0.5

    # Chain.
    min_weight_submission_interval_blocks: int = 100

    def __post_init__(self) -> None:
        if self.max_concurrency < 1:
            raise ValueError("max_concurrency must be >= 1")
        if self.per_miner_timeout_s <= 0:
            raise ValueError("per_miner_timeout_s must be positive")
        if self.challenge_deadline_ms <= 0:
            raise ValueError("challenge_deadline_ms must be positive")
