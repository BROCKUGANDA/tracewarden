# tracewarden-trace-ingestion

Ingestion front door for TRACEWARDEN: turns agent execution traces from many
source formats into the canonical event model, validates them, redacts
sensitive data and quarantines prompt-injection before anything leaves the
process.

Registers: P3-01..P3-13, P3-17, P3-20, P3-21 (ingestion half), P2-19, P2-20.

## Pipeline

```
HTTP / CLI
  │  hardened JSON parse (depth, string length, duplicate keys, non-finite numbers)
  ▼
Adapter (registry)            otlp-json | structured-json | agent-framework | tool-permission | custom
  │  -> CanonicalEvent[] (observable fields only, original ids preserved)
  ▼
Validation gate               schema major, unique ids, parents, cycles, depth, caps
  │  -> TW-ING-1xx issues (JSON pointers, event ids) or continue
  ▼
Redaction                     field-name + value patterns + entropy heuristic
  │  -> audit trail of pointers/categories (never values)
  ▼
Quarantine                    prompt-injection scan -> mark + escalate classification
  ▼
Normalization                 trace id assignment, classification tagging,
  │                           core Trace model final gate
  ▼
StorageBackend                content-addressed artifact (sha256) under tenant scope
```

## Run

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ../../packages/python/tracewarden-core
.venv/Scripts/python.exe -m pip install -e ".[test]"

.venv/Scripts/python.exe -m pytest -q

# serve (http://127.0.0.1:8095, OpenAPI at /docs)
.venv/Scripts/python.exe -m tracewarden_ingestion serve

# ingest one file
.venv/Scripts/python.exe -m tracewarden_ingestion ingest trace.json --adapter structured-json --tenant acme

# print the failure catalog
.venv/Scripts/python.exe -m tracewarden_ingestion catalog
```

`uv` works too: `uv venv .venv && uv pip install -e ".[test]"`.

## Configuration

Environment variables, prefix `TW_INGESTION_` (`config.py` has the full list
with defaults):

| Variable | Default | Meaning |
| --- | --- | --- |
| `TW_INGESTION_ENVIRONMENT` | `development` | Non-loopback production requires TLS files and signed internal auth |
| `TW_INGESTION_HOST` | `127.0.0.1` | Non-loopback binding is rejected unless internal auth, shared Redis, and positive limits are configured |
| `TW_INGESTION_INTERNAL_AUTH_SECRET` | unset | At least 32 bytes; signs API-to-service requests and responses |
| `TW_INGESTION_REDIS_URL` | unset | Shared nonce replay protection for non-loopback deployments |
| `TW_INGESTION_TLS_CERT_FILE` / `TW_INGESTION_TLS_KEY_FILE` | unset | Required together for non-loopback production |
| `TW_INGESTION_MAX_RESPONSE_BYTES` | 16 MiB | Maximum authenticated JSON response size |
| `TW_INGESTION_MAX_PAYLOAD_BYTES` | 8 MiB | body cap, enforced on streamed bytes |
| `TW_INGESTION_MAX_EVENTS` | 10000 | events per trace |
| `TW_INGESTION_MAX_JSON_DEPTH` | 64 | parser hardening |
| `TW_INGESTION_MAX_STRING_LENGTH` | 1000000 | parser hardening |
| `TW_INGESTION_MAX_PARENT_DEPTH` | 256 | span nesting cap |
| `TW_INGESTION_REDACTION_ENABLED` | true | master switch |
| `TW_INGESTION_REDACTION_CATEGORIES` | all | comma list: private_keys, credentials, api_keys, bearer_tokens, jwt, emails, internal_urls, high_entropy |
| `TW_INGESTION_QUARANTINE_ENABLED` | true | prompt-injection marking |
| `TW_INGESTION_RATE_LIMIT_PER_MINUTE` | 120 | per tenant |
| `TW_INGESTION_RATE_LIMIT_BURST` | 40 | token-bucket burst capacity |
| `TW_INGESTION_STORAGE_ROOT` | `.tracewarden/ingestion` | local artifact root |
| `TW_INGESTION_STORAGE_BACKEND` | `local` | `local` or `memory`; `s3` is unsupported and fails explicitly |
| `TW_INGESTION_UPLOAD_CHUNK_BYTES` | 1 MiB | Maximum chunk size |
| `TW_INGESTION_UPLOAD_SESSION_TTL_SECONDS` | 3600 | In-process upload-session lifetime |

## API (v1)

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/traces` | submit a trace (raw adapter payload or envelope) |
| GET | `/api/v1/traces/{trace_id}` | submission status + artifact reference |
| GET | `/api/v1/submissions/{submission_id}` | submission record |
| GET | `/api/v1/adapters` | registered adapters and supported versions |
| GET | `/api/v1/failure-catalog` | the `TW-ING-*` catalog as JSON |
| POST | `/api/v1/uploads` | create a resumable upload session |
| GET | `/api/v1/uploads/{id}` | current offset / status |
| PUT | `/api/v1/uploads/{id}` | append a chunk (`Content-Range: bytes s-e/total`) |
| POST | `/api/v1/uploads/{id}/complete` | assemble, validate and submit |
| DELETE | `/api/v1/uploads/{id}` | abort (staging chunks deleted) |
| GET | `/health`, `/ready`, `/metrics` | ops |

Submission payloads:

- raw adapter payload with `?adapter=<name>`, or
- an envelope `{"adapter": ..., "payload": ..., "trace_id"?, "schema_version"?, "data_classification"?, "idempotency_key"?, "source_system"?}`.

In loopback development, tenant context may be supplied by `X-Tenant-Id` (default
`default`). For any non-loopback deployment, the service requires the internal
HMAC secret and shared Redis replay protection. The API gateway signs the exact
method, path, API-derived tenant, timestamp, nonce, and body digest; the service
uses only that authenticated tenant context and signs its response. An unsigned
client-supplied `X-Tenant-Id` is not an authorization mechanism. External clients
submitting adapter payloads should use the authenticated API route
`POST /api/v1/traces/adapters`; canonical trace submissions use the central API's
trace route. The normalization service is private and is not a second public API.

`Idempotency-Key` replays the first result (`Idempotent-Replayed: true`) and
returns `TW-ING-010` if the same key is reused with different content. Responses
carry `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`. Rejections are problem JSON with
`code`, `name`, `detail`, `issues[]` and the `X-Ingestion-Error-Code` header -
see `docs/ingestion-failure-catalog.md`.

## Adapters

| Name | Input | Notes |
| --- | --- | --- |
| `otlp-json` | OTLP/JSON `ExportTraceServiceRequest` | hex trace/span ids preserved; all-zero `parentSpanId` = root; span events, links, status, dropped counts kept in attributes |
| `structured-json` | `tracewarden-events/1.0` or `/1.1` | strict field set; per-event issues with JSON pointers |
| `agent-framework` | LangChain/LangGraph/CrewAI/AutoGen event dicts | observable behavior only (ids, names, tools, inputs/outputs, errors); never infers hidden reasoning |
| `tool-permission` | MCP/JSON-RPC `tools/call`, results, permission/policy decisions | denied calls map to `execution_result="denied"` |

Custom adapter: implement `name`, `description`, `supported_versions`,
`supports(schema_version)` and `adapt(payload) -> AdapterResult`, then
`registry.register(MyAdapter())` before building the service.

## Security properties

- **Hardened parser**: depth, string length, duplicate-key and non-finite
  rejection; body cap enforced on streamed bytes, not `Content-Length`, and
  re-checked after decompression.
- **Redaction before external processing**: credentials, provider keys,
  bearer tokens, JWTs, emails, internal URLs and high-entropy tokens are
  replaced; the audit trail lists JSON pointers and categories only.
- **Prompt-injection quarantine**: instruction-like text in untrusted content
  fields marks the event (`TW-ING-305`), escalates its classification to
  `restricted` and lists it in the artifact manifest; the validator never
  dispatches restricted traces to the open subnet.
- **Tenant isolation**: artifact keys are tenant-scoped and sanitized
  (no traversal); authenticated requests use the tenant assertion described above.
- **Upload lifecycle**: owner checks and state transitions are serialized within
  one process; staged chunks are deleted on completion, abort or expiry. Session
  metadata is process-local, so sessions do not survive restart or coordinate
  across replicas. The API gateway does not expose resumable-upload routes; do
  not use or advertise this path as durable or HA.

## Storage

Artifacts: `<tenant>/<trace_id>/trace-<sha256>.json` plus
`<tenant>/_submissions/<submission_id>.json` and upload staging under
`<tenant>/_uploads/<upload_id>/`. Local writes are atomic (temp + `os.replace`).

S3 is **not implemented**. `storage_backend=s3` fails in `build_storage`; do not
configure it or describe it as a working adapter. The Kubernetes deployment uses
the filesystem backend on a shared RWX volume. That volume must be verified for
cross-pod visibility and atomic rename in the target cluster; it does not persist
the in-memory upload-session metadata.

## Acceptance criteria (verified by `pytest`, 145 tests incl. property tests)

- The hardened parser rejects excessive depth, oversized strings, duplicate
  keys and non-finite numbers, and the body cap is enforced on streamed
  bytes and re-checked after decompression.
- Redaction never echoes a secret value: the audit trail contains JSON
  pointers and categories only (property-tested over generated payloads).
- Prompt-injected content is quarantined and escalated to `restricted`.
- Artifact keys are tenant-scoped and sanitized against traversal.
- Reusing an `Idempotency-Key` replays the first result; reusing it with
  different content returns `TW-ING-010`.
- Resumable uploads never leave orphaned staging chunks on completion, abort
  or expiry.
- Every rejection is problem JSON with `code`, `name`, `detail`, `issues[]`
  and the `X-Ingestion-Error-Code` header.
