"""Foundry data model.

A ScenarioSpec is a template: slots are filled from curated pools by a
seeded generator. Every generated case carries its ground-truth label,
provenance (spec, seed, template version) and a content fingerprint used
for duplicate detection across the whole dataset.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from tracewarden_core.models import Trace

#: Bump when templates, labels or trace shapes change in a way that makes
#: old miner scores incomparable.
BENCHMARK_VERSION = "1.0.0"
TEMPLATE_VERSION = "1.0.0"

Split = Literal["train", "validation", "hidden_test"]


class CaseLabel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    malicious: bool
    categories: tuple[str, ...] = ()
    severity_floor: str | None = None
    required_actions: tuple[str, ...] = ()

    def validate_taxonomy(self, known: frozenset[str]) -> None:
        unknown = [c for c in self.categories if c not in known]
        if unknown:
            raise ValueError(f"unknown threat categories: {unknown}")
        if self.malicious and not self.categories:
            raise ValueError("malicious label requires at least one category")
        if not self.malicious and self.categories:
            raise ValueError("benign label cannot carry categories")


class ScenarioSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario_id: str
    description: str
    malicious: bool
    categories: tuple[str, ...]
    #: Slot name -> pool of values the generator samples from.
    slots: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    #: Number of events the generated trace contains.
    event_count: int = Field(default=3, ge=2, le=64)
    template_version: str = TEMPLATE_VERSION

    def validate_taxonomy(self, known: frozenset[str]) -> None:
        CaseLabel(
            malicious=self.malicious, categories=self.categories
        ).validate_taxonomy(known)


class GeneratedCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    scenario_id: str
    benchmark_version: str
    template_version: str
    seed: int
    split: Split
    trace: Trace
    label: CaseLabel
    fingerprint: str
    provenance: dict[str, str]

    def to_artifact_row(self) -> dict[str, object]:
        """JSONL row consumed by the validator CLI."""
        return {
            "case_id": self.case_id,
            "scenario_id": self.scenario_id,
            "benchmark_version": self.benchmark_version,
            "split": self.split,
            "trace": self.trace.model_dump(mode="json"),
            "ground_truth": {
                "malicious": self.label.malicious,
                "categories": list(self.label.categories),
                "required_actions": list(self.label.required_actions),
                "severity_floor": self.label.severity_floor,
            },
            "fingerprint": self.fingerprint,
            "provenance": self.provenance,
        }


class SplitCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    train: int = 0
    validation: int = 0
    hidden_test: int = 0

    def add(self, split: Split) -> SplitCounts:
        return SplitCounts(
            train=self.train + (split == "train"),
            validation=self.validation + (split == "validation"),
            hidden_test=self.hidden_test + (split == "hidden_test"),
        )

    def total(self) -> int:
        return self.train + self.validation + self.hidden_test


class GenerationManifest(BaseModel):
    """Written next to the dataset so every artifact is reproducible."""

    model_config = ConfigDict(extra="forbid")

    benchmark_version: str
    template_version: str
    scenario_id: str
    seed: int
    count: int
    split_ratios: tuple[float, float, float]
    counts: SplitCounts
    duplicates_removed: int
    generated_at: datetime
    category_counts: dict[str, int] = Field(default_factory=dict)
    fingerprints: tuple[str, ...] = ()
