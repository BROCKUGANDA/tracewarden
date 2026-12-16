# Incentive mechanism

The subnet rewards miners for accurate, well-evidenced, honestly-calibrated
agent-trace analysis and turns those scores into emissions. This document
explains how scores are computed (matching `tracewarden-core`) and how the
design resists gaming.

## Score components

A miner response is scored on six components, each in `[0, 1]`, defined by
`ScoreComponents` in the shared contracts:

| Component           | What it measures                                              |
| ------------------- | ------------------------------------------------------------- |
| `detection`         | Did it find the real issues and not miss them?                 |
| `evidence`          | Do its findings cite events that actually exist in the trace? |
| `remediation`       | Are the recommended actions correct and usable?               |
| `calibration`       | Is confidence honest (Brier / ECE)?                            |
| `false_positive`    | How much noise did it raise? (`1 - FDR`)                       |
| `latency_reliability` | Was it fast enough, and available?                          |

## Weights

Default weights (`DEFAULT_SCORING_WEIGHTS` / `ScoringWeights`), summing to 1:

| Component           | Weight |
| ------------------- | ------ |
| detection           | 0.30   |
| evidence            | 0.20   |
| remediation         | 0.20   |
| calibration         | 0.15   |
| false_positive      | 0.10   |
| latency_reliability | 0.05   |

The composite score is the weighted sum, clamped to `[0, 1]`
(`composite_score`). Weights are versioned configuration, never hardcoded in
services, so a methodology change is auditable.

## How components are computed

- **Evidence**: `verify_response` credits each finding by the fraction of its
  cited events that resolve in the trace, penalizing contradictions. See ADR
  0005.
- **Calibration**: `calibration_score = 1 - ECE` over equal-width confidence
  bins; `brier_score` is the mean squared error between confidence and
  correctness.
- **False positive**: `false_positive_score = 1 - FDR` where
  `FDR = FP / (TP + FP)`; a miner that raises no flags scores 1.
- **Latency/reliability**: `1 - latency/deadline` (0 at the deadline),
  scaled by availability.

## From scores to emissions

`normalize_weights` maps hotkey scores to integer `u16` weights summing to
`65535`:

- only positive scorers participate,
- at most `uid_max` hotkeys get weight (Bittensor's UID space),
- allocation is proportional, with the integer remainder distributed to the
  largest fractional parts deterministically (ties broken by hotkey),
- all-zero input yields an empty submission rather than a fabricated uniform
  one.

The chain turns these weights into emissions according to its own
mechanism; TRACEWARDEN does not invent emission numbers.

## Anti-gaming design

- **Evidence cost.** Fabricating findings is punished: ungrounded high
  severity/confidence is `contradicted`, and credit is
  `max(0, valid - contradictory) / total`.
- **Calibration.** Claiming 0.95 everywhere when right 60% of the time scores
  poorly via ECE; honest confidence pays.
- **False-positive penalty.** Spamming low-quality flags lowers `1 - FDR`.
- **Determinism.** Scoring is a pure function of (response, trace, weights),
  so the same input scores the same on every validator; disagreement is a bug
  or a version mismatch, not noise.
- **Versioning.** `benchmark_version` and `scoring_version` are recorded per
  evaluation so a changed benchmark or methodology is visible.
- **Sybil cost.** Chain registration cost plus the top-`uid_max`
  normalization cap limit how many identities a single operator can profitably
  run.

## Known open questions

- Optimal weight tuning as benchmark difficulty changes.
- Whether duplicate-response detection should be a scored component or a
  hard gate.
- Collusion detection across miners sharing responses.

## Concentration simulation (2026-12-16)

Runnable artefact: `scripts/demo/incentive_sim.py` (stdlib only, seeded).
Model: 100 miners draw quality ~ Beta(8, 3); a colluding fraction copies
the best miner's response and takes the shipped duplicate-response
suspicion penalty (0.5x, applied once in `ResponseEvaluator`); rewards are
proportional to effective score. Output (seed=42):

```text
collusion_fraction  reward_gini  top5_share
0.0                 0.1058       0.0659
0.1                 0.1185       0.0685
0.3                 0.1318       0.0721
```

Reading: under this detection assumption, copying is self-defeating —
colluders earn half the leader's score, so concentration rises only
slightly with collusion fraction. The simulation sweeps concentration
only; it does not promise returns, predict emissions, or model adaptive
attackers who evade duplicate detection. Re-run with:
`python scripts/demo/incentive_sim.py --seed 42`.
