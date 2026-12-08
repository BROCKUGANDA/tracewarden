# tracewarden-sdk

Python client for the TRACEWARDEN API: typed models, auth providers,
retries with backoff, and structured errors, sync and async.

## Install and test

```bash
uv run --project . pytest -q
```

## Acceptance criteria (verified by `pytest`, 16 tests in `tests/test_client.py`)

- Requests carry the configured auth and parse typed responses; cursors are
  followed across pages until exhausted.
- HTTP errors map to SDK exceptions: 401/403 to an auth error, 404 to a not
  found error, and a schema drift to a validation error.
- 503 is retried and then succeeds; exhausted retries raise the unavailable
  error; 400 is never retried; `Retry-After` (seconds or a date) is honoured.
- Transport failures are wrapped, not leaked raw.
- The async client round-trips and retries like the sync one, and backoff
  grows then caps.
