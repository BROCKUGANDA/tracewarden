# tracewarden-core

Shared domain logic for the TRACEWARDEN subnet: pydantic models, evidence
verification, calibration, composite scoring and weight normalization.

## Install and test

```bash
uv run --project . pytest -q
```

## Acceptance criteria (verified by `pytest`, 28 tests)

- A finding whose evidence references exist and support every claim is
  graded `verified`; missing references lower its credit; a finding with no
  valid evidence is `unsupported` (`tests/test_evidence.py`).
- A high-severity, high-confidence finding without evidence is marked
  `contradicted`, never verified.
- A response's evidence score is the mean credit of its findings and updates
  each finding's verification status; a response with no findings scores
  zero.
- Composite scoring requires weights that sum to 1, is bounded to [0, 1],
  and a perfect response scores 1 (`tests/test_scoring.py`).
- Latency credit degrades to zero at the deadline and is scaled by
  availability.
- Calibration: a perfectly calibrated set has zero error, overconfidence has
  positive error, the Brier score stays in [0, 1], and mismatched lengths or
  out-of-range confidences are rejected (`tests/test_calibration.py`).
- Weights normalize to `U16_MAX`, split proportionally, ignore negative
  scores, honour the uid cap and minimum uid count, are deterministic, and
  an all-zero input yields an empty mapping (`tests/test_weights.py`).
