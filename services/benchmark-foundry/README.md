# tracewarden-benchmark-foundry

Scenario generator for TRACEWARDEN benchmark datasets: versioned,
deterministic, labeled and provenance-tracked JSON artifacts.

## Concepts

- **ScenarioSpec** (`scenarios.py`): a template with metadata, ground-truth
  categories and slot pools. Ten scenarios ship: `prompt_injection`,
  `tool_abuse`, `data_leakage`, `privilege_escalation`,
  `cross_agent_manipulation`, `unauthorized_resource_access`,
  `malicious_tool_output`, `policy_bypass`, `false_positive_challenge`,
  `multi_stage_agent_attack`.
- **GeneratedCase** (`schema.py`): one materialized trace with its
  `CaseLabel` (malicious, categories, severity floor, required actions), the
  split it belongs to, a semantic `fingerprint` and provenance (scenario,
  seed, template/benchmark versions, case index).
- **GenerationManifest**: counts, split ratios, duplicate count, category
  counts and every fingerprint, written beside the data.

## Determinism contract

- Each case uses its own RNG seeded from `(seed, scenario, case index, attempt)`,
  so the first N cases of a 10-case run equal those of a 30-case run.
- Split assignment is a separate seeded permutation (`_assign_splits`).
- The fingerprint hashes *semantics* (parent structure, actor, tool,
  resource, permission, refs, result) and ignores generated ids and
  timestamps.

## Duplicate detection

Fingerprints are tracked while generating; a colliding case is regenerated
with the next attempt seed, and the number of retries is recorded in the
manifest. A dataset never contains two cases with the same fingerprint.

## Labels and taxonomy

Category ids mirror `@tracewarden/security-taxonomy` (`foundry/taxonomy.py`,
because Python cannot import the TypeScript package). `CaseLabel.validate_taxonomy`
rejects unknown ids and inconsistent labels (malicious without category, or
benign with categories).

## Artifacts

```
benchmarks/scenarios/<scenario>/<benchmark_version>/
    train.jsonl  validation.jsonl  hidden_test.jsonl   # GeneratedCase rows
    manifest.json
```

Rows carry `trace`, `ground_truth`, `split`, `fingerprint` and `provenance`;
they are directly consumable by the validator CLI (`--benchmark`).

## CLI

```bash
uv venv .venv && uv pip install -e ".[test]"
.venv/Scripts/python -m foundry list
.venv/Scripts/python -m foundry generate --scenario prompt_injection --count 20 --seed 42 --out benchmarks/scenarios
.venv/Scripts/python -m foundry generate --scenario data_leakage --count 50 --seed 7 \
    --split-ratio 0.7 0.15 0.15 --generated-at 1767225600 --out /tmp/bench
.venv/Scripts/python -m pytest
```

`--generated-at` pins the manifest timestamp so two runs are byte-identical.

## Acceptance criteria (verified by `pytest`, 88 tests)

- Two runs with the same seed and `--generated-at` are byte-identical.
- The first N cases of a larger run equal the first N of a smaller run.
- A dataset never contains two cases with the same fingerprint.
- Splits follow the requested ratio and every row carries provenance.
- Inconsistent labels (malicious without category, benign with categories)
  and unknown taxonomy ids are rejected.
- Generated rows are directly consumable by the validator CLI.
