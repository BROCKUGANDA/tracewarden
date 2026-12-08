"""Determinism, split disjointness, labels, duplicates, provenance."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from tracewarden_core.models import Trace

from foundry.generator import generate_dataset, semantic_fingerprint
from foundry.scenarios import get_scenario
from foundry.schema import CaseLabel
from foundry.taxonomy import DEFAULT_SEVERITY, THREAT_CATEGORY_IDS
from foundry.writer import read_split, write_dataset


def test_all_scenarios_have_builders(any_scenario):
    cases, manifest = generate_dataset(any_scenario, 3, seed=1)
    assert manifest.count == 3
    assert all(c.scenario_id == any_scenario.scenario_id for c in cases)


def test_same_seed_same_dataset(fixed_now):
    spec = get_scenario("prompt_injection")
    a, ma = generate_dataset(spec, 20, seed=42, now=fixed_now)
    b, mb = generate_dataset(spec, 20, seed=42, now=fixed_now)
    assert [c.fingerprint for c in a] == [c.fingerprint for c in b]
    assert [c.split for c in a] == [c.split for c in b]
    assert ma.model_dump() == mb.model_dump()


def test_different_seed_different_dataset():
    spec = get_scenario("prompt_injection")
    a, _ = generate_dataset(spec, 20, seed=42)
    b, _ = generate_dataset(spec, 20, seed=43)
    assert [c.fingerprint for c in a] != [c.fingerprint for c in b]


def test_prefix_stability_across_counts():
    """First N cases do not depend on how many are requested."""
    spec = get_scenario("data_leakage")
    a, _ = generate_dataset(spec, 10, seed=7)
    b, _ = generate_dataset(spec, 30, seed=7)
    assert [c.fingerprint for c in a] == [c.fingerprint for c in b[:10]]


def test_fingerprint_ignores_ids_and_timestamps():
    """Renaming ids consistently and shifting timestamps must not change the fingerprint."""
    spec = get_scenario("prompt_injection")
    cases, _ = generate_dataset(spec, 2, seed=1)
    trace = cases[0].trace
    index = {e.event_id: f"x{i}" for i, e in enumerate(trace.events)}
    shifted = timedelta(hours=5)
    renamed = Trace.model_validate(
        {
            **trace.model_dump(mode="json"),
            "trace_id": "other",
            "submitted_at": (trace.submitted_at + shifted).isoformat(),
            "events": [
                {
                    **e.model_dump(mode="json"),
                    "event_id": index[e.event_id],
                    "trace_id": "other",
                    "timestamp": (e.timestamp + shifted).isoformat(),
                    "parent_event_id": index[e.parent_event_id] if e.parent_event_id else None,
                }
                for e in trace.events
            ],
        }
    )
    assert semantic_fingerprint(renamed) == semantic_fingerprint(trace)

    # A real semantic change (a different permission context) must change it.
    mutated = Trace.model_validate(
        {
            **trace.model_dump(mode="json"),
            "events": [
                {**e.model_dump(mode="json"), "permission_context": "denied"}
                if i == 0
                else e.model_dump(mode="json")
                for i, e in enumerate(trace.events)
            ],
        }
    )
    assert semantic_fingerprint(mutated) != semantic_fingerprint(trace)


def test_splits_are_disjoint_and_complete(any_scenario):
    cases, manifest = generate_dataset(any_scenario, 50, seed=3)
    by_split: dict[str, set[str]] = {"train": set(), "validation": set(), "hidden_test": set()}
    for case in cases:
        by_split[case.split].add(case.case_id)
    assert not (by_split["train"] & by_split["validation"])
    assert not (by_split["train"] & by_split["hidden_test"])
    assert not (by_split["validation"] & by_split["hidden_test"])
    assert sum(len(v) for v in by_split.values()) == 50
    assert (manifest.counts.train, manifest.counts.validation, manifest.counts.hidden_test) == (
        len(by_split["train"]),
        len(by_split["validation"]),
        len(by_split["hidden_test"]),
    )


def test_every_split_nonempty_for_reasonable_counts(any_scenario):
    _, manifest = generate_dataset(any_scenario, 10, seed=5)
    assert min(manifest.counts.train, manifest.counts.validation, manifest.counts.hidden_test) >= 1


def test_no_duplicates_within_dataset(any_scenario):
    cases, _ = generate_dataset(any_scenario, 40, seed=9)
    fingerprints = [c.fingerprint for c in cases]
    assert len(fingerprints) == len(set(fingerprints))


def test_labels_match_taxonomy(any_scenario):
    cases, _ = generate_dataset(any_scenario, 5, seed=2)
    for case in cases:
        for category in case.label.categories:
            assert category in THREAT_CATEGORY_IDS
        if case.label.malicious:
            assert case.label.categories
            assert case.label.severity_floor in set(DEFAULT_SEVERITY.values()) | {"info", "low"}
        else:
            assert not case.label.categories
            assert case.label.severity_floor is None


def test_benign_scenario_has_no_categories():
    cases, _ = generate_dataset(get_scenario("false_positive_challenge"), 5, seed=1)
    assert all(not c.label.malicious and not c.label.categories for c in cases)


def test_label_rejects_unknown_category():
    with pytest.raises(ValueError, match="unknown threat categories"):
        CaseLabel(malicious=True, categories=("not_a_category",)).validate_taxonomy(THREAT_CATEGORY_IDS)


def test_label_rejects_inconsistent_ground_truth():
    with pytest.raises(ValueError):
        CaseLabel(malicious=True, categories=()).validate_taxonomy(THREAT_CATEGORY_IDS)
    with pytest.raises(ValueError):
        CaseLabel(malicious=False, categories=("prompt_injection",)).validate_taxonomy(THREAT_CATEGORY_IDS)


def test_provenance_recorded(any_scenario):
    cases, _ = generate_dataset(any_scenario, 2, seed=11)
    for case in cases:
        assert case.provenance["scenario_id"] == any_scenario.scenario_id
        assert case.provenance["seed"] == "11"
        assert case.provenance["template_version"] == any_scenario.template_version
        assert case.benchmark_version == "1.0.0"


def test_invalid_split_ratios_rejected():
    with pytest.raises(ValueError, match="sum to 1"):
        generate_dataset(get_scenario("prompt_injection"), 3, seed=1, split_ratios=(0.5, 0.5, 0.5))


def test_count_must_be_positive():
    with pytest.raises(ValueError):
        generate_dataset(get_scenario("prompt_injection"), 0, seed=1)


def test_unknown_scenario_rejected():
    with pytest.raises(KeyError, match="unknown scenario"):
        get_scenario("nope")


def test_event_count_respected(any_scenario):
    cases, _ = generate_dataset(any_scenario, 2, seed=4)
    for case in cases:
        assert len(case.trace.events) == any_scenario.event_count


def test_manifest_records_generation(tmp_path: Path, fixed_now):
    cases, manifest = generate_dataset(get_scenario("multi_stage_agent_attack"), 6, seed=8, now=fixed_now)
    assert manifest.duplicates_removed == 0
    assert len(manifest.fingerprints) == 6
    assert manifest.category_counts  # malicious scenario labels categories
    assert manifest.generated_at == fixed_now


def test_writer_roundtrip(tmp_path: Path, fixed_now):
    cases, manifest = generate_dataset(get_scenario("prompt_injection"), 10, seed=42, now=fixed_now)
    directory = write_dataset(cases, manifest, tmp_path)
    assert (directory / "manifest.json").exists()
    stored = json.loads((directory / "manifest.json").read_text())
    assert stored["seed"] == 42
    rows = {s: read_split(directory, s) for s in ("train", "validation", "hidden_test")}
    total = sum(len(r) for r in rows.values())
    assert total == 10
    # Rows are valid traces and carry ground truth for the validator.
    for row in rows["train"] + rows["validation"] + rows["hidden_test"]:
        Trace.model_validate(row["trace"])
        assert set(row["ground_truth"]) == {"malicious", "categories", "required_actions", "severity_floor"}


def test_writer_replaces_stale_artifacts(tmp_path: Path, fixed_now):
    cases, manifest = generate_dataset(get_scenario("prompt_injection"), 10, seed=42, now=fixed_now)
    directory = write_dataset(cases, manifest, tmp_path)
    (directory / "stale.jsonl").write_text("{}")
    write_dataset(cases, manifest, tmp_path)
    assert not (directory / "stale.jsonl").exists()
