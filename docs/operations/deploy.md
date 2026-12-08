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

## Deploy to production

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
