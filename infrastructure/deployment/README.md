# Deployment runbook

## Environments

| Environment | How it runs                          | Manifests                              |
| ----------- | ------------------------------------ | -------------------------------------- |
| local       | docker compose                       | `infrastructure/docker`                |
| staging     | Kubernetes                           | `infrastructure/kubernetes/overlays/staging` |
| production  | Kubernetes                           | `infrastructure/kubernetes/overlays/production` |

## Local

```sh
cp infrastructure/docker/.env.example infrastructure/docker/.env
docker compose -f infrastructure/docker/docker-compose.yml up --build
```

- API: <http://localhost:8000>
- Web: <http://localhost:3000>
- Grafana: <http://localhost:3001> (admin / `GRAFANA_ADMIN_PASSWORD`)
- Prometheus: <http://localhost:9090>

## Staging / production (Kubernetes)

1. Build and push images tagged with the release version:
   ```sh
   docker build -f infrastructure/docker/api.Dockerfile -t registry.example.com/tracewarden/api:0.1.0 .
   docker push registry.example.com/tracewarden/api:0.1.0
   ```
   (Repeat for `web`, `miner`, `validator`; their entrypoints are in
   `services/miner-runtime` and `services/validator-runtime`.)
2. Ensure secrets and config maps exist in the target namespace.
3. Render and review the diff:
   ```sh
   kubectl kustomize infrastructure/kubernetes/overlays/production > /tmp/rendered.yaml
   diff -u <(kubectl get -f /tmp/rendered.yaml -o yaml) /tmp/rendered.yaml
   ```
4. Apply:
   ```sh
   kubectl apply -k infrastructure/kubernetes/overlays/production
   ```
5. Watch rollout:
   ```sh
   kubectl -n tracewarden rollout status deploy/tracewarden-api
   kubectl -n tracewarden rollout status deploy/tracewarden-web
   ```

## Rollback

```sh
kubectl -n tracewarden rollout undo deploy/tracewarden-api
```

## Post-deploy verification

- `GET /healthz` returns `{"status":"ok"}`.
- Grafana request-rate and error-rate panels look normal.
- No crash-looping pods: `kubectl -n tracewarden get pods`.
