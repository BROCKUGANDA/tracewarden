# Signed webhook delivery

TRACEWARDEN records webhook events and delivery attempts in PostgreSQL. The API
does not make endpoint requests inline with an analysis request. A separate
worker leases due delivery rows, signs the event body, performs one attempt,
and records success, retry timing, or a dead letter.

## Endpoint management

All routes use the `/api/v1/billing` prefix and require a TRACEWARDEN API key.
Creating, changing, rotating, deleting, and replaying deliveries requires an
administrator role. Endpoint reads and delivery history use the caller's
credential scopes.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/webhook-events` | List supported event types |
| GET | `/webhook-endpoints` | List tenant endpoints and secret readiness |
| POST | `/webhook-endpoints` | Create an endpoint; returns its signing secret once |
| PATCH | `/webhook-endpoints/{id}` | Change URL, subscriptions, state, or description |
| POST | `/webhook-endpoints/{id}/rotate-secret` | Replace the signing secret; returns it once |
| DELETE | `/webhook-endpoints/{id}` | Remove an endpoint and its queued deliveries |
| GET | `/webhook-deliveries` | Read tenant delivery history; supports `limit` and `dead_letter` |
| POST | `/webhook-deliveries/{id}/replay` | Requeue a dead letter for an administrator |

The legacy `/api/v1/webhooks` subscription route is deprecated and stored-only;
it does not send requests. Use the signed endpoint routes above.

Endpoint URLs must use HTTPS and cannot include URL credentials or fragments,
local hostnames, or non-public IP literals. The same validation runs in the
endpoint service and in the delivery transport. Existing endpoints created
before encrypted secret persistence show `delivery_secret_configured: false`;
rotate their secrets before expecting the worker to deliver them.

## Signed request contract

The worker serializes a stable JSON event envelope containing `id`, `type`,
`created`, `resource`, and `data`. Requests include:

- `X-Tracewarden-Signature: t=<unix-seconds>,v1=<hex-HMAC-SHA256>`
- `X-Tracewarden-Idempotency-Key`, stable for the event and endpoint
- `X-Tracewarden-Event-Id`
- `X-Tracewarden-Event-Type`
- `Content-Type: application/json`

The signature is `HMAC-SHA256(secret, "<timestamp>.<raw-request-body>")`. Receivers
should verify the unmodified bytes, reject timestamps outside the five-minute
window, and deduplicate by idempotency key. The API includes a matching verifier
in `tracewarden_api.commercial.webhooks.verify_webhook_signature`.

The current analysis lifecycle emits `analysis.completed` for success or
failure and `finding.high_severity` for high or critical findings. Payloads
contain stable record references and summary fields, not raw trace events.

## Delivery worker

Run one worker alongside the API:

```sh
cd services/api
TRACEWARDEN_WEBHOOK_DELIVERY_MODE=http \
  uv run python -m tracewarden_api.webhook_worker
```

The API and worker must share `TRACEWARDEN_WEBHOOK_SECRET_ENCRYPTION_KEY`. The
key must be a managed random value in production. Signing secrets are stored as
AES-256-GCM ciphertext bound to the tenant and endpoint IDs, alongside a
separate one-way hash. The API returns plaintext only when an endpoint is
created or its secret is rotated. Keep backups of the encryption key; losing it
makes stored secrets unusable, and affected endpoints must be rotated.

`TRACEWARDEN_WEBHOOK_DELIVERY_MODE` defaults to `disabled`. `http` enables the
guarded HTTPS transport. `local` uses a deterministic in-memory transport that
does not open sockets; it is for local demonstrations and tests and its
`delivered` state is synthetic. It is rejected in production.

The worker claims due rows with PostgreSQL `FOR UPDATE SKIP LOCKED`, records a
lease, commits the claim, then performs network I/O. An expired lease can be
reclaimed after a worker crash. Before processing, the worker atomically renews
the still-live claim for at least 60 seconds; stale claims are skipped. This is
at-least-once delivery; receivers must use the idempotency key. SQLite ignores
row locks and supports only one local worker. The worker is separate from API
replicas so API restarts do not own delivery scheduling.

Apply database migrations with `alembic upgrade head` before starting the
worker. Existing endpoint rows have no recoverable plaintext secret and need a
one-time secret rotation. The production Compose stack includes the worker.
Kubernetes uses a separate worker Deployment and expects a dedicated
`tracewarden-webhook-worker-secrets` Secret containing only
`TRACEWARDEN_DATABASE_URL` and `TRACEWARDEN_WEBHOOK_SECRET_ENCRYPTION_KEY`, plus
a `tracewarden-webhook-worker-config` ConfigMap included in the base manifests.
Provision the Secret through the deployment's secret manager; the worker does
not mount the API secret or unrelated payment credentials.

## Network and retry behavior

The HTTP transport verifies TLS certificates and hostnames, ignores proxy
environment variables, resolves the host immediately before each attempt,
rejects the entire DNS answer set if any address is non-public, and connects to
the selected numeric address while retaining the hostname for TLS SNI and the
HTTP `Host` header. It does not follow redirects. Request bodies are limited to
256 KiB; the response body is read only up to 4 KiB and is not persisted. The
socket timeout is capped at 30 seconds.

2xx responses are delivered. Network failures, 408, 425, 429, and 5xx responses
are retried with exponential backoff starting at 30 seconds and capped at one
hour, up to five attempts. Other 4xx responses are dead-lettered immediately.
Administrators can replay dead letters after correcting the endpoint or
receiver. Deployment egress rules should still restrict worker traffic to
approved public HTTPS destinations; no real external endpoint was exercised by
the local test suite.
