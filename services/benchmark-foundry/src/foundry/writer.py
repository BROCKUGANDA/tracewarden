"""Artifact layout for generated benchmarks.

    benchmarks/scenarios/<scenario>/<benchmark_version>/
        train.jsonl
        validation.jsonl
        hidden_test.jsonl
        manifest.json

Each JSONL row is a GeneratedCase.to_artifact_row() (trace + ground truth +
provenance), directly consumable by the validator CLI.
"""

from __future__ import annotations

import json
from pathlib import Path

from foundry.schema import GeneratedCase, GenerationManifest

SPLIT_FILES = {
    "train": "train.jsonl",
    "validation": "validation.jsonl",
    "hidden_test": "hidden_test.jsonl",
}
MANIFEST_FILE = "manifest.json"


def scenario_dir(root: Path, scenario_id: str, benchmark_version: str) -> Path:
    return Path(root) / scenario_id / benchmark_version


def write_dataset(
    cases: list[GeneratedCase],
    manifest: GenerationManifest,
    out_root: Path,
) -> Path:
    """Write split files + manifest; returns the scenario directory."""
    directory = scenario_dir(out_root, manifest.scenario_id, manifest.benchmark_version)
    if directory.exists():
        # Replace rather than merge: stale rows from an older seed would
        # silently corrupt the split.
        for child in directory.iterdir():
            if child.is_file():
                child.unlink()
    directory.mkdir(parents=True, exist_ok=True)

    by_split: dict[str, list[GeneratedCase]] = {s: [] for s in SPLIT_FILES}
    for case in cases:
        by_split[case.split].append(case)
    for split, filename in SPLIT_FILES.items():
        with (directory / filename).open("w", encoding="utf-8", newline="\n") as fh:
            for case in by_split[split]:
                fh.write(json.dumps(case.to_artifact_row(), sort_keys=True) + "\n")

    (directory / MANIFEST_FILE).write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return directory


def read_split(directory: Path, split: str) -> list[dict]:
    path = Path(directory) / SPLIT_FILES[split]
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]
