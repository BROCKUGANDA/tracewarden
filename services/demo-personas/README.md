# tracewarden-demo-personas

Five functionally different miner personas for the signature demo. Every
persona is a real `Analyzer` over the real trace, wrapped by the real
`MinerService` from `tracewarden-miner-runtime`. None of them replays a
prewritten response: each one *does something different* to the analysis, and
the validator's real evaluator (evidence verification, detection, calibration,
false-positive, remediation, latency) scores the consequences.

| persona | behavior | what it probes |
| --- | --- | --- |
| alpha | full rule set, grounded evidence, honest confidence | a competent miner |
| beta | high-precision rules only, one evidence ref dropped | incomplete evidence |
| gamma | full rule set + unrelated low-confidence findings | excessive false positives |
| delta | caches its answer and replays it after rotation | stale answers |
| epsilon | grounded findings + invented event references | fabricated evidence |

Delta's cache is keyed by the *challenge nonce*: within one rotation it
answers once and replays that answer for later challenges (legitimate reuse of
its own work), but after the challenge set rotates it still replays the old
answer, which the validator's `duplicate_response_across_rotations` check
flags. That is a behavioral property of the persona, not a scripted outcome.

Hotkeys are demo labels (`demo-alpha-...`), never real Bittensor hotkeys.

## Run

```bash
uv run python -m pytest -q
```

## Acceptance criteria (verified by `pytest`, 6 tests)

- All five personas build distinct analyzers (`PERSONA_ORDER` has no
  duplicates).
- Alpha produces grounded findings on the planted attack; beta keeps only
  high-precision findings and drops evidence refs.
- Gamma adds unrelated low-confidence findings; epsilon references events
  that do not exist in the trace; delta replays its cached answer across a
  rotation.
- Personas are deterministic: the same trace and context produce the same
  result.
