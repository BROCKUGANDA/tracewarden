# Ingestion failure catalog

Every rejection from the trace-ingestion gate carries a stable `TW-ING-<n>` code
(section 22 of the platform spec). Codes never change meaning; new failure modes get
new numbers. The machine-readable source is `tracewarden_ingestion/codes.py`
(`CATALOG`), also served at `GET /api/v1/failure-catalog`; a test keeps this document
in sync with it.

The `name` column matches the issue vocabulary of `validateTrace` in
`@tracewarden/shared-types` and `tracewarden-core` where they overlap
(`unsupported_schema_version`, `malformed_event`, `missing_timestamp`,
`duplicate_event_id`, `invalid_parent`, `cycle`).

Rejections return an RFC 7807-style problem body:

```json
{ "status": 422, "code": "TW-ING-104", "name": "duplicate_event_id",
  "detail": "1 issue(s) rejected the trace",
  "issues": [{"code": "TW-ING-104", "name": "duplicate_event_id",
              "message": "duplicate event_id 'e1'", "event_id": "e1"}] }
```

The same code is always in the `X-Ingestion-Error-Code` response header.

`TW-ING-305` (prompt injection) is non-fatal: the trace is accepted with the
affected events quarantined (`status: accepted_quarantined`).

| Code | Name | HTTP | Category | Fatal | Description | Remediation |
| ---- | ---- | ---- | -------- | ----- | ----------- | ----------- |
| `TW-ING-001` | `empty_body` | 400 | transport | yes | The request body was empty. | Send a JSON submission envelope or adapter payload. |
| `TW-ING-002` | `invalid_json` | 400 | transport | yes | The request body is not valid JSON. | Fix the JSON syntax; the error detail reports the offending position. |
| `TW-ING-003` | `payload_too_large` | 413 | limit | yes | The submission exceeds the configured maximum payload size. | Reduce the trace size or raise TW_INGESTION_MAX_PAYLOAD_BYTES; split large traces. |
| `TW-ING-004` | `unsupported_media_type` | 415 | transport | yes | The Content-Type is not accepted. | Send application/json (or text/plain for pre-serialized JSON payloads). |
| `TW-ING-005` | `unsupported_content_encoding` | 415 | transport | yes | The Content-Encoding is not accepted. | Send the body uncompressed or with gzip/deflate. |
| `TW-ING-006` | `unknown_adapter` | 400 | adapter | yes | No adapter with the requested name is registered. | GET /api/v1/adapters lists the registered adapter names. |
| `TW-ING-007` | `adapter_error` | 422 | adapter | yes | The selected adapter could not map the payload onto canonical events. | Check the adapter's documented input shape in the service README. |
| `TW-ING-008` | `invalid_envelope` | 400 | transport | yes | The submission envelope is malformed. | Send {"adapter": str, "payload": object, optional trace_id/source_system/schema_version/data_classification/idempotency_key}. |
| `TW-ING-009` | `rate_limited` | 429 | limit | yes | The tenant exceeded its ingestion rate limit. | Retry after the Retry-After header; request a quota increase if sustained. |
| `TW-ING-010` | `idempotency_conflict` | 409 | idempotency | yes | The idempotency key was already used with different content. | Use a new idempotency key for the changed payload, or resend the original. |
| `TW-ING-011` | `upload_not_found` | 404 | upload | yes | The upload session does not exist. | Create a session with POST /api/v1/uploads. |
| `TW-ING-012` | `upload_incomplete` | 409 | upload | yes | The upload session has not received all bytes yet. | Append the remaining bytes then POST /api/v1/uploads/{id}/complete. |
| `TW-ING-013` | `upload_offset_mismatch` | 409 | upload | yes | The appended chunk does not start at the current upload offset. | GET /api/v1/uploads/{id} for the current offset and resume from there. |
| `TW-ING-014` | `upload_checksum_mismatch` | 422 | upload | yes | The declared sha256 of the completed upload does not match the received bytes. | Abort the session and re-upload the payload. |
| `TW-ING-015` | `upload_expired` | 410 | upload | yes | The upload session expired before completion. | Create a new session and re-upload. |
| `TW-ING-016` | `upload_too_large` | 413 | limit | yes | The upload session exceeds its maximum size. | Split the trace or create a session with a larger limit (bounded by config). |
| `TW-ING-101` | `unsupported_schema_version` | 422 | schema | yes | The payload schema version is not supported by this adapter. | Use a supported major version (see GET /api/v1/adapters); migrate older payloads. |
| `TW-ING-102` | `malformed_event` | 422 | schema | yes | An event or the payload does not match the canonical event schema. | Fix the event fields reported under issues[].pointer. |
| `TW-ING-103` | `missing_timestamp` | 422 | schema | yes | An event has no timestamp. | Every event needs an ISO-8601 timestamp with an offset or an epoch value. |
| `TW-ING-104` | `duplicate_event_id` | 422 | integrity | yes | Two events in the trace share the same event_id. | Event ids must be unique within a trace; regenerate ids for the duplicates. |
| `TW-ING-105` | `invalid_parent` | 422 | integrity | yes | An event references a parent_event_id that is not in the trace. | Emit the parent event, or set parent_event_id to null for roots. |
| `TW-ING-106` | `cycle` | 422 | integrity | yes | Parent links form a cycle. | A parent graph must be acyclic; fix the back-edge reported in issues[]. |
| `TW-ING-107` | `empty_trace` | 422 | schema | yes | The trace contains no events. | Submit at least one event. |
| `TW-ING-108` | `trace_id_mismatch` | 422 | integrity | yes | Events belong to a different trace id than the submission declares. | Keep one trace id per submission; split multi-trace payloads. |
| `TW-ING-109` | `too_many_events` | 413 | limit | yes | The trace exceeds the configured event cap. | Split the trace or raise TW_INGESTION_MAX_EVENTS. |
| `TW-ING-110` | `nesting_too_deep` | 422 | integrity | yes | The event parent chain is deeper than the configured maximum. | Flatten the span hierarchy or raise TW_INGESTION_MAX_PARENT_DEPTH. |
| `TW-ING-111` | `invalid_timestamp` | 422 | schema | yes | An event timestamp could not be parsed. | Use ISO-8601 with an offset (2026-01-01T00:00:00Z) or epoch seconds/ms/us/ns. |
| `TW-ING-301` | `parse_depth_exceeded` | 413 | security | yes | The JSON document nests deeper than the parser hardening limit. | Flatten the payload; deeply nested JSON is rejected to bound parser work. |
| `TW-ING-302` | `string_too_long` | 413 | security | yes | A string value exceeds the configured maximum length. | Reference large content (input_ref/output_ref) instead of inlining it. |
| `TW-ING-303` | `duplicate_json_key` | 400 | security | yes | A JSON object repeats a key, which can smuggle a second value past parsers. | Serialize each object key once. |
| `TW-ING-304` | `non_finite_number` | 400 | security | yes | The JSON contains NaN or Infinity, which are not valid JSON numbers. | Use finite numbers; represent unknown values as null or a string. |
| `TW-ING-305` | `prompt_injection_quarantined` | 207 | security | no | Instruction-like content was found in untrusted trace text; the affected events are quarantined (kept locally, escalated to restricted classification, never dispatched to the open subnet). | Treat the trace as untrusted; review quarantine[] in the artifact manifest. |

## Code ranges

- `TW-ING-0xx` - transport, envelope, limits, idempotency and uploads.
- `TW-ING-1xx` - schema and structural integrity (shared trace vocabulary).
- `TW-ING-3xx` - parser hardening and security (quarantine).
