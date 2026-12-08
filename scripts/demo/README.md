# Signature demo

A runnable, local, end-to-end walkthrough of one TRACEWARDEN evaluation round
(spec section 27): a controlled synthetic agent trace goes to five
functionally different miner personas, the real validator evaluates and ranks
them, weights are prepared and submitted to a **simulated** local chain, and a
remediation replay gives a verdict.

Nothing here is a prewritten script passed off as analysis. The personas are
real analyzers served by the real miner HTTP runtime; the validator is the
real `tracewarden_validator` runtime; scoring, evidence verification and weight
normalization are the real functions from `tracewarden-core`.

## What actually runs

| Stage | Implementation | Status |
| --- | --- | --- |
| Scenario | `benchmark-foundry` `generate_dataset("multi_stage_agent_attack", seed)` | real |
| Miner fleet | 5 × FastAPI/uvicorn `tracewarden_miner` services, HMAC auth + nonce replay protection | real |
| Personas | `services/demo-personas` analyzers over the real trace | real |
| Validator | `ValidatorRuntime.run_round` × 2 rotations, `ChallengeDispatcher` | real |
| Evidence / scoring | `verify_response`, 6 score components, `composite_score` | real |
| Weights | `normalize_weights` → u16, `LocalChainClient.submit_weights` | **simulated chain** |
| Bittensor submission | `BittensorChainClient` | unavailable here (reports why) |
| Remediation replay | `ReplayRemediationEvaluator` (external sandbox only if configured) | real local replay |

The `LocalChainClient` submission is clearly labeled simulated in the output:
its block number and `local-…` transaction id are deterministic local labels,
not Bittensor chain data. The orchestrator also *attempts* the real
`BittensorChainClient` and records its refusal instead of inventing a result.

## Prerequisites

- Python 3.11+ and [uv](https://docs.astral.sh/uv/).
- The `demo-personas` environment (installs the miner, validator and foundry
  packages from this repo as editable dependencies):

```bash
cd services/demo-personas
uv venv .venv
uv pip install -e ".[test]"
cd ../..
```

## Run the demo

From the repository root:

```bash
services/demo-personas/.venv/Scripts/python.exe scripts/demo/orchestrate.py
```

On Linux/macOS use `services/demo-personas/.venv/bin/python`.

Options:

```bash
# another scenario / seed
services/demo-personas/.venv/Scripts/python.exe scripts/demo/orchestrate.py \
    --scenario privilege_escalation --seed 7

# issue a different case after the challenge rotation: the cached-answer
# persona then replays its first answer and is flagged (duplicate_response_across_rotations)
services/demo-personas/.venv/Scripts/python.exe scripts/demo/orchestrate.py \
    --rotate-to false_positive_challenge

# also copy demo-run.json where the Next.js page reads it
services/demo-personas/.venv/Scripts/python.exe scripts/demo/orchestrate.py \
    --web-out apps/web/public/demo/demo-run.json

# a checked-in trace instead of the foundry
services/demo-personas/.venv/Scripts/python.exe scripts/demo/orchestrate.py \
    --trace scripts/demo/fixtures/signature-trace.json
```

Outputs land in `scripts/demo/out/` (git-ignored):

- `demo-run.json` — the machine-readable run the web page renders,
- `demo-report.md` — the human-readable report,
- `records/` — the validator's JSONL evaluation and weight-submission records.

## Tests

```bash
services/demo-personas/.venv/Scripts/python.exe -m pytest scripts/demo/test_orchestrate.py -q
services/demo-personas/.venv/Scripts/python.exe -m pytest services/demo-personas/tests -q
```

The orchestrator test runs the whole pipeline and asserts the five personas
produce distinct outcomes and the submission record is labeled simulated.

## Personas

| Persona | Behavior | Expected signal |
| --- | --- | --- |
| alpha | full rule set, grounded evidence, honest confidence | high composite |
| beta | high-precision rules only, one evidence ref dropped | evidence < detection |
| gamma | grounded findings + speculative extras on innocent events | false-positive penalty |
| delta | caches its answer and replays it after a rotation | `duplicate_response_across_rotations` |
| epsilon | grounded findings + invented event references | `fabricated_event_ref` |

## Web page

`apps/web` renders the produced `demo-run.json` at `/research/signature-demo`
(see `apps/web/src/app/(workspace)/research/signature-demo/page.tsx`). Copy the
file with `--web-out apps/web/public/demo/demo-run.json` or set
`NEXT_PUBLIC_DEMO_RUN_URL` to a served URL.
