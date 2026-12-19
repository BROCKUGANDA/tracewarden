# Runbook: deploy

## Pre-flight

- [ ] CI green on the release commit (`ci.yml`: TS, Python, OpenAPI, YAML).
- [ ] Images built and pushed with the release tag.
- [ ] No open `critical`/`high` security incidents.
- [ ] Database migrations reviewed (back up Postgres + MinIO first).
- [ ] You know the rollback command.

## Deploy to staging

```sh
kubectl apply -k infrastructure/kubernetes/overlays/staging
kubectl -n tracewarden-staging rollout status deploy/tracewarden-api
kubectl -n tracewarden-staging rollout status deploy/tracewarden-web
```

Smoke test staging:

```sh
curl -fsS https://staging-api.tracewarden.example/healthz
```

Soak for at least the agreed window; check Grafana for error-rate and
latency regressions.

## Deploy to production on Render (managed)

`render.yaml` declares the API, web, Postgres and Key Value services. The API
runs with `TRACEWARDEN_ENVIRONMENT=production`, which is fail-closed: it will
not start until every required value below is set.

Before syncing the Blueprint, set these `sync: false` values in the Render
dashboard:

- `TRACEWARDEN_PUBLIC_APP_URL` — must be `https://…`.
- `TRACEWARDEN_CORS_ORIGINS` — the web origin(s), comma separated.
- `TRACEWARDEN_WEBHOOK_SIGNING_SECRET` and
  `TRACEWARDEN_WEBHOOK_SECRET_ENCRYPTION_KEY` — random, non-default values.
- `TRACEWARDEN_PAYMENT_PROVIDER` — `paystack` or `dodo` (`local` is refused).
- `TRACEWARDEN_GAMMA_NETUID` and `TRACEWARDEN_GAMMA_SERVICE_HOTKEY` — the
  mainnet subnet values. `TRACEWARDEN_GAMMA_NETWORK` is set to `finney` in the
  Blueprint; testnet defaults are refused in production.
- `TRACEWARDEN_RESEND_API_KEY`, `TRACEWARDEN_EMAIL_FROM`,
  `TRACEWARDEN_EMAIL_REPLY_TO`, `TRACEWARDEN_OWNER_NOTIFY_EMAIL` if email is
  enabled.
- Web: `TRACEWARDEN_API_URL` (the API origin),
  `TRACEWARDEN_WEB_SESSION_SECRET` (32 bytes, hex or base64url), and
  `TRACEWARDEN_DEMO_API_KEY` (the shared judge-demo credential from
  `python -m tracewarden_api.commercial.seed --demo`; unset disables the
  one-click demo login with `demo_unavailable`).

Enable **internal authentication** on the `tracewarden-redis` Key Value
instance. Production refuses a Redis URL without a password.

Then sync the Blueprint and confirm the API starts (a refused start is the
guard working, not a platform fault). Smoke test:

```sh
curl -fsS https://<api-host>/healthz
curl -fsS https://<web-host>/
```

Rollback on Render: redeploy the previous commit from the dashboard (or
`render deploys create <service-id> --commit <sha>`); the database migration
rollback notes above still apply.

## Deploy to production (Kubernetes)

1. Announce in the ops channel.
2. Render and diff:
   ```sh
   kubectl kustomize infrastructure/kubernetes/overlays/production > /tmp/prod.yaml
   kubectl diff -f /tmp/prod.yaml
   ```
3. Apply:
   ```sh
   kubectl apply -k infrastructure/kubernetes/overlays/production
   ```
4. Watch:
   ```sh
   kubectl -n tracewarden rollout status deploy/tracewarden-api
   kubectl -n tracewarden get pods -w
   ```

## Verify

- `/healthz` returns `{"status":"ok"}`.
- Error rate and p95 latency in Grafana are within baseline.
- Miners still receive challenges; validator submits weights.
- No crash loops: `kubectl -n tracewarden get pods`.

## Rollback

```sh
kubectl -n tracewarden rollout undo deploy/tracewarden-api
kubectl -n tracewarden rollout undo deploy/tracewarden-web
```

If a migration caused the issue, restore from the pre-deploy backup and
coordinate with the database owner.

## Post-deploy

- Update the release notes.
- Close the deploy ticket with the verification evidence.
