# tracewarden-evidence-verification

The Evidence Verification Engine (Intelligence, P5-09..P5-16). It judges whether
a miner's findings are actually grounded in the trace, producing **versioned**
verdicts instead of a single pass/fail.

The basic `verify_finding`/`verify_response` in `tracewarden-core` is unchanged;
this service imports the core models and runs the richer check set.

## Checks

| id | What it verifies |
|----|------------------|
| `event_reference` | every cited event exists, belongs to this trace, and matches the claimed relationship |
| `evidence_existence` | at least one cited reference resolves |
| `timestamp_consistency` | cited ancestors are not timestamped after their descendants |
| `causal_chain` | no orphan parents; causal claims respect ancestry and clock order |
| `unsupported_claim` | severity/confidence are backed by resolvable supporting citations |
| `classification_consistency` | cited events plausibly support the claimed category and severity (taxonomy profiles) |
| `contradictory_evidence` | an event is not cited both supporting and rebutting; rebuttal does not outweigh support |
| `confidence_consistency` | confidence does not exceed what the evidence supports (over/under-confidence) |
| `duplicate_finding` | the same (category, severity, evidence) claim is not restated under a new id |
| `provenance` | records miner, protocol/model/benchmark versions and the verification run id |

Each finding gets a weighted check score, a status
(`verified` / `partially_verified` / `contradicted` / `unsupported`) and reasons.
The response gets an aggregate verdict plus a `Provenance` record.

## Versions

- `verification_schema_version` (`1.0.0`) — the verdict object shape.
- `checks_version` (`1.0.0`) — the check set / check behaviour. Each check also
  carries its own `version`, echoed in every `CheckOutcome`.

Both are embedded in every verdict and in the OpenAPI description.

## API

```bash
uv sync --extra test
uv run uvicorn tracewarden_evidence.app:app --port 8091
```

- `POST /api/v1/verify` — `{trace, response, model_version?, benchmark_version?, run_id?}` → `{verdict, checks_run}`
- `GET /api/v1/checks` — the registered checks and their versions
- `GET /health` — versions
- `/docs` / `/openapi.json`

## CLI

```bash
uv run tracewarden-evidence checks
uv run tracewarden-evidence verify --trace trace.json --response response.json --pretty
```

Exit code is 0 for `verified`/`partially_verified`, 1 otherwise.

## Tests

```bash
uv run pytest
```

Every check has a positive and a negative fixture; the unsupported-claim,
contradictory-evidence, duplicate and over-confidence negatives are all rejected.

## Acceptance criteria (verified by `pytest`, 32 tests)

- Every registered check has a positive and a negative fixture, and the
  negatives (unsupported claim, contradictory evidence, duplicate,
  over-confidence) are rejected (`tests/test_checks.py`).
- The engine embeds `verification_schema_version` and `checks_version` in each
  verdict, and every `CheckOutcome` echoes its check's own version
  (`tests/test_engine.py`).
- The CLI `checks` and `verify` commands use the same registered check set and
  exit 0 only for `verified` / `partially_verified` (`tests/test_cli.py`).
