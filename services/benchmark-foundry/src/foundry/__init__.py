"""Benchmark scenario foundry: versioned, deterministic, labeled datasets."""

from foundry.schema import (
    BENCHMARK_VERSION,
    CaseLabel,
    GeneratedCase,
    GenerationManifest,
    ScenarioSpec,
)
from foundry.generator import generate_dataset
from foundry.scenarios import SCENARIOS, get_scenario

__all__ = [
    "BENCHMARK_VERSION",
    "CaseLabel",
    "GeneratedCase",
    "GenerationManifest",
    "SCENARIOS",
    "ScenarioSpec",
    "generate_dataset",
    "get_scenario",
]
