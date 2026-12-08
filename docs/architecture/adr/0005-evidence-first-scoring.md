# 0005: Evidence-first scoring

- Status: Accepted
- Date: 2026-12-08

## Context

Miners return findings in prose with a confidence number. A convincing
narrative is cheap to generate and hard to trust: an LLM can describe a
plausible attack that never happened in the trace. If validators reward
plausibility alone, the incentive is to produce confident-sounding output,
not correct analysis.

## Options

1. **Confidence-only scoring** - reward the miner's own confidence. Cheap,
   but gameable and ungrounded.
2. **Evidence-first scoring** - require every finding to cite concrete trace
   events; verify the citations before granting credit.

## Decision

We score evidence before anything else. `tracewarden_core.evidence.verify_response`
walks each finding's `EvidenceRef`s and checks that the referenced
`event_id`s exist in the submitted trace:

- no evidence → `unsupported`, zero credit;
- some refs missing → `partially_verified`, credit scaled by the fraction
  that resolve;
- high severity with high confidence but no valid ref → `contradicted`;
- all refs resolve → `verified`.

Per-finding credit is `max(0, valid - contradictory) / total`. The response's
evidence score is the mean per-finding credit, and it feeds the `evidence`
component (weight 0.20 by default) of the composite score.

## Consequences

- Hallucinated findings cannot earn full credit; the cost of fabricating is
  paid in score.
- The trace must be available to the validator at scoring time.
- Miners are pushed to analyze thoroughly and cite precisely, which is the
  behavior we actually want.
- Evidence verification is cheap (set membership), so it can run on every
  response.
