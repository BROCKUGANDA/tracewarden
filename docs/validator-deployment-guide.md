# Validator deployment guide

For operators running an **independent** TRACEWARDEN validator: a stake-backed
Bittensor validator that challenges miners, verifies their evidence, scores
them and sets chain weights. The code is `services/validator-runtime`
(`tracewarden_validator`).

All commands in this guide were run in this repository on Windows with the
service venv (`.venv/Scripts/python`); on Linux/macOS use `.venv/bin/python`.
Live reads and writes must name the intended network. No mainnet write has been
executed or verified by this guide.

## 1. What a validator does

```
ValidatorRuntime.run_round(case)                         runtime.py
  ├─ chain.metagraph(netuid)        registered miners + endpoints
  ├─ chain.challenge_rotation      current challenge set version
  ├─ issue_challenge(case)         Challenge payload; ground truth stays private
  ├─ ChallengeDispatcher.dispatch  httpx, bounded concurrency, timeouts, size cap
  ├─ ResponseEvaluator.evaluate    schema → evidence verify → 6 components → composite
  └─ store.add_evaluation          MinerEvaluationRecord (JSONL)
runtime.aggregate(rounds)           per-miner mean composite + suspicion penalty
runtime.submit_weights             normalize_weights → chain.submit_weights → record
```

The validator trusts nothing from miners: each response is schema-validated,
its `challenge_id` must match, and its evidence is checked against the trace
before any component is credited.

## 2. Install

```bash
cd services/validator-runtime
uv venv .venv
uv pip install -e ".[test]"
.venv/Scripts/python -m pytest -q
```

Observed: `46 passed in 0.76s`.

## 3. Configuration

`ValidatorConfig` (`config.py`) - every tunable is explicit so a methodology
change is auditable:

| Field | Default | Meaning |
| --- | --- | --- |
| `netuid` | `1` | Subnet id (CLI: `--netuid`) |
| `validator_hotkey` | `validator-local` | Identity |
| `benchmark_version` | `1.0.0` | Recorded on every evaluation |
| `scoring_version` | `1.0.0` | `SCORING_VERSION`; bump when methodology changes |
| `weights` | `ScoringWeights()` | detection .30, evidence .20, remediation .20, calibration .15, false_positive .10, latency .05 |
| `max_concurrency` | `8` | Parallel miner dispatches |
| `per_miner_timeout_s` | `10.0` | Declared per-miner timeout (validated; the CLI constructs `ChallengeDispatcher` with its own `timeout_s`) |
| `challenge_deadline_ms` | `5_000` | Deadline advertised to miners and used for latency scoring |
| `max_response_bytes` | `2_000_000` | Response size cap |
| `benign_verdict_base_confidence` | `0.7` | Reserved scoring knob (the current evaluator derives benign confidence from component scores) |
| `suspicion_penalty` | `0.5` | Multiplier when a suspicion flag fires |
| `min_weight_submission_interval_blocks` | `100` | Chain weight rate limit - submissions closer than this are skipped |

Weights must sum to 1 (`ScoringWeights` validates this).

## 4. Wallet setup

**requires a configured target network and wallet.** The CLI does not create
subnets or set owner emissions; use the official operator workflow for those
actions. See `docs/subnet/bittensor-setup.md` sections 3-5:

```bash
btcli wallet new_coldkey --wallet.name tw-test
btcli wallet new_hotkey  --wallet.name tw-test --wallet.hotkey validator-1
btcli stake add --amount 100 --wallet.name tw-test --wallet.hotkey validator-1 --netuid <NETUID>
```

The hotkey is what miners see in `X-Tracewarden-Hotkey` and what they hold a
shared secret for. Rotate secrets by updating `TW_VALIDATOR_SECRETS` on miners
and `secrets` on the validator together.

## 5. Challenge sourcing

Challenges are built from **benchmark cases**: a trace plus private ground
truth (`challenge.BenchmarkCase`, `GroundTruth` with `malicious`,
`categories`, `required_actions`, `severity_floor`).

Generate benchmark data with benchmark-foundry (**verified locally**):

```bash
cd services/benchmark-foundry
.venv/Scripts/python -m foundry list
.venv/Scripts/python -m foundry generate --scenario prompt_injection --count 50 \
    --seed 42 --generated-at 1767225600 --out C:/Users/HP/tmp/twbench
```

Rows in `train.jsonl` / `validation.jsonl` / `hidden_test.jsonl` are directly
consumable by `--benchmark` (each carries `case_id`, `trace`,
`ground_truth`, `benchmark_version`). Use the hidden test split for
evaluation and keep it out of miner hands.

Challenge rotation (`chain.challenge_rotation`) versions the challenge set;
the same response fingerprint reappearing across rotations is flagged
`duplicate_response_across_rotations`.

## 6. Scoring versions

- `SCORING_VERSION` (`config.py`) is bumped when the methodology changes and
  is written into every `MinerEvaluationRecord` and `WeightSubmissionRecord`.
- `BENCHMARK_VERSION` is bumped when the benchmark changes.
- Historical records therefore stay interpretable; never silently change
  weights under an old version.

Six components (`evaluation.py`): detection, evidence (`verify_response`),
remediation (`ReplayRemediationEvaluator`), calibration
(`calibration_score`), false positive (`false_positive_score`), latency
reliability (`latency_reliability_score`). Composite =
`composite_score(components, weights)`, multiplied by `suspicion_penalty` if
flags fired.

## 7. Running a round

`C:/Users/HP/tmp` below is this machine's scratch directory; substitute your own path.

**verified locally**, against a running local miner:

```bash
# miners.json: [{"hotkey": "...", "base_url": "http://127.0.0.1:9100", "secret_hex": "..."}]
.venv/Scripts/python -m tracewarden_validator \
    --benchmark C:/Users/HP/tmp/twbench/prompt_injection/1.0.0/validation.jsonl \
    --miners C:/Users/HP/tmp/twrun/miners.json \
    --records C:/Users/HP/tmp/twrun/records
```

Observed:

```
miner-1: mean=0.6879 effective=0.6879 n=1 flags=-
weights submitted at block 3 (1 miners)
```

`--status --network <network> --netuid <netuid>` performs read-only status
checks without benchmark or miner files. Normal evaluation is non-submitting
by default; pass `--submit` to request weight submission. On non-local
networks, the CLI requires interactive confirmation text matching the network
and netuid. With no valid responses it prints `no valid miner responses;
nothing to score or submit` and exits 1.

## 8. Weight submission with confirmation

`runtime.submit_weights`:

1. `prepare_weights`: `normalize_weights` over effective scores (positive
   scorers only, at most `uid_max`, u16 summing to 65535).
2. Skip if the last submission was fewer than
   `min_weight_submission_interval_blocks` ago.
3. `chain.submit_weights(netuid, weights)`.
4. Persist a `WeightSubmissionRecord` (submission id, weights, block, tx hash,
   scoring/benchmark versions, participating miners).

Under `LocalChainClient` this records a submission (`tx_hash`
`local-00000003`) - **verified locally**. `BittensorChainClient` reads the
metagraph, registration, and visible weight state, and submits weights through
the pinned SDK policy/intent path. After a non-local submission, read back the
finalized state; do not treat an extrinsic receipt alone as confirmation.
Mainnet subnet registration, owner emission changes, and Alpha market reads
are not currently exposed by this adapter and have not been verified here.

## 9. Monitoring

- Records in `--records`: `evaluations.jsonl` (component breakdown, composite,
  suspicion flags, versions) and `weight_submissions.jsonl`.
- CLI stderr summarizes dispatch failures by reason; a silent empty result is
  never reported as success.
- Durable checks for a production deployment: response rate per miner,
  timeout rate, invalid-schema rate, mean composite drift between scoring
  versions, and time since the last weight submission.
- The API (`services/api`) has models for `validator_identities`,
  `weight_submission_records` and `evaluation_results`, but no ingestion
  endpoint for validator records exists yet; the JSONL files are the
  authoritative record. `infrastructure/monitoring` provides Prometheus/Loki
  scrape configuration and Grafana datasource provisioning (no dashboards
  are checked in); the services expose metrics only once instrumented in a
  deployed build.

## 10. Checklist

1. Register and stake a validator hotkey using the official operator workflow;
   the TRACEWARDEN CLI does not register a subnet or stake funds.
2. Provision benchmark splits; keep hidden test private.
3. Share secrets with miners out of band; run them at reachable URLs.
4. Run a local round against your miners and inspect the records.
5. Verify the configured network/netuid, live cost policy, and funded wallet.
6. Submit weights only with explicit `--submit` and typed confirmation, then
   verify finalized state before monitoring.

Related: `docs/economics/incentive-mechanism.md`,
`docs/subnet/bittensor-setup.md`, `docs/miner-integration-guide.md`,
`services/validator-runtime/README.md`.
