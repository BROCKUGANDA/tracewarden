# tracewarden-validator-runtime

Subnet validator for TRACEWARDEN: dispatches signed challenges to registered
miners, verifies and scores their responses, normalizes weights and submits
them through a `ChainClient`.

## Pipeline

```
ValidatorRuntime.run_round(case)
  ├─ chain.metagraph(netuid)        registered miners + endpoints
  ├─ chain.challenge_rotation      current challenge set version
  ├─ issue_challenge(case)         Challenge payload (ground truth stays private)
  ├─ ChallengeDispatcher.dispatch  httpx async, bounded concurrency, timeouts, size cap
  ├─ ResponseEvaluator.evaluate    schema → evidence verify → components → composite
  └─ store.add_evaluation         MinerEvaluationRecord (JSONL)
runtime.aggregate(rounds)          per-miner mean composite, suspicion penalty
runtime.submit_weights           normalize_weights → chain.submit_weights → WeightSubmissionRecord
```

## Score components

Computed independently from `tracewarden-core` primitives:

| Component | Source |
|-----------|--------|
| detection | ground-truth category recall (verdict accuracy on benign cases) |
| evidence | `verify_response(...).score` |
| remediation | `RemediationEvaluator` — `ReplayRemediationEvaluator` replays recommended actions over the trace |
| calibration | `calibration_score` over finding confidences + verdict confidence |
| false_positive | `false_positive_score(TP, FP)` against ground truth |
| latency_reliability | `latency_reliability_score(observed_ms, deadline_ms)` |

Composite: `composite_score(components, config.weights)`. Suspicious-pattern
flags multiply the composite by `config.suspicion_penalty`.

## Suspicious patterns

- `fabricated_event_ref`: a finding cites an event id not in the trace.
- `duplicate_response_across_rotations`: the same content fingerprint was
  returned in an earlier challenge rotation (rotated challenges make this
  impossible for an honest miner).

## Chain adapters

- `ChainClient` (`chain/client.py`): the only chain surface the validator uses.
- `LocalChainClient`: deterministic in-memory implementation for tests and
  local runs. It only returns data explicitly registered with it.
- `BittensorChainClient` (`chain/bittensor_client.py`): real implementation
  over the `bittensor` SDK v11 `Subtensor` API (metagraph with axon endpoint
  mapping, registration lookups, weight submission through the intent
  pipeline under a `bt.Policy` spend cap). It was verified live against the
  Bittensor testnet and end-to-end on devnet (registration, stake and an
  on-chain weight submission that was read back from the chain state). The
  SDK does not install on Windows; it runs in WSL/Linux (see
  `docs/subnet/bittensor-setup.md`). Writes refuse without a funded wallet
  rather than fabricating a result.

## Records

`RecordStore` writes append-only JSONL (`evaluations.jsonl`,
`weight_submissions.jsonl`). Every record carries `scoring_version` and
`benchmark_version` so historical scores remain interpretable.

## Run

```bash
uv venv .venv && uv pip install -e ".[test]"
.venv/Scripts/python -m pytest
# Read-only JSON status (no benchmark file or transaction)
.venv/Scripts/python -m tracewarden_validator --status --network mainnet --netuid 1
# Evaluation only by default; submitting weights requires explicit opt-in
.venv/Scripts/python -m tracewarden_validator --benchmark cases.jsonl --miners miners.json
.venv/Scripts/python -m tracewarden_validator --benchmark cases.jsonl --miners miners.json --network mainnet --netuid 1 --submit
```

Network-mode weight submission prompts for the exact text `SUBMIT WEIGHTS <network> <netuid>`;
without a matching interactive confirmation no transaction is submitted. The
status command currently reports registration and weight readback only; subnet
emissions and Alpha market fields are explicitly marked unsupported by the
adapter. Bittensor registration/emission changes are chain extrinsics, not
Solidity contracts, and are not exposed by this CLI.

## Acceptance criteria (verified by `pytest`)

- A fabricated event reference in a miner response is flagged
  (`fabricated_event_ref`) and lowers the miner's composite.
- A response copied across challenge rotations is flagged.
- Every evaluation record carries `scoring_version` and `benchmark_version`.
- Normalized weights are u16 ints summing to 65535, and a failed submission
  is recorded, never silently dropped.
- `LocalChainClient` returns only data explicitly registered with it.
- Network evaluation does not submit weights unless `--submit` is provided and
  a non-local transaction is confirmed interactively.
- Read-only status output includes network, netuid, block, registration and
  visible weight state without invoking transaction methods.
- In WSL/Linux, live tests read the testnet metagraph and gamma state, and a
  weight submission is planned then refused for the unfunded wallet without
  spending anything.
