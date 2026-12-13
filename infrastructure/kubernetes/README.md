# TRACEWARDEN Kubernetes deployments

The existing Kustomize base deploys the API, web application, and webhook
worker. The base now also includes the private trace-ingestion service and its
internal API contract. Staging and production extend that base.

## Production prerequisites

This is an HA application tier, not a self-contained database or ingress
distribution. Before applying production resources, provide:

- Managed PostgreSQL and Redis endpoints, credentials, network access, and
  backups. The API and ingestion pods share Redis; ingestion replay keys use a
  dedicated key prefix.
- A shared filesystem `StorageClass` named `tracewarden-rwx` that supports
  `ReadWriteMany`, atomic rename on one filesystem, and the declared capacity.
  The current artifact backend is filesystem-based; the S3 backend is not
  implemented.
- An ingress controller with class `nginx`, a working `NetworkPolicy`
  controller, and the Kubernetes metrics API for HPAs.
- A public TLS Secret named `tracewarden-public-tls` for the host configured
  in `overlays/production/ingress.yaml`; replace `tracewarden.example.com`
  with the deployment's real hostname.
- A TLS certificate/key Secret named `tracewarden-ingestion-tls` with
  `tls.crt`, `tls.key`, and `ca.crt`. The server certificate must include the
  service DNS name `tracewarden-ingestion` in its SAN; the API uses `ca.crt`
  to verify the internal HTTPS connection.
- A 32-byte-or-longer shared HMAC value in Secret
  `tracewarden-ingestion-auth`, key `shared-secret`.
- Existing managed-service/API Secrets and ConfigMaps: `tracewarden-api-secrets`,
  `tracewarden-web-secrets`, `tracewarden-api-config`, and
  `tracewarden-web-config`. Include the database URL, Redis URL, webhook and
  session secrets, `TRACEWARDEN_PUBLIC_APP_URL`, and HTTPS CORS origins as
  required by the API. Do not commit credentials or TLS keys.

Create the ingestion Secrets from files managed outside the repository, for
example:

```sh
kubectl create secret generic tracewarden-ingestion-auth -n tracewarden \
  --from-file=shared-secret=/secure/path/tracewarden-ingestion-hmac
kubectl create secret generic tracewarden-ingestion-tls -n tracewarden \
  --from-file=tls.crt=/secure/path/trace-ingestion.crt \
  --from-file=tls.key=/secure/path/trace-ingestion.key \
  --from-file=ca.crt=/secure/path/trace-ingestion-ca.crt
```

The Kustomize resources reference managed PostgreSQL/Redis and these Secrets;
they do not create or rotate them. The application tier is scaled across at
least two pods per service, while the filesystem PVC must be truly shared.
Resumable upload/status operations use process-local state and are not exposed
through the public API gateway in this topology; only synchronous adapter
ingestion is HA. Do not claim the upload path is HA until its session state is
shared and distributed transitions are coordinated.

## Database migrations and rollout

Build/push the API, web, and ingestion images and update image tags in the
selected overlay and its matching migration Job. Create the namespace,
managed-service Secrets/ConfigMaps, and `tracewarden-ingestion-client-config`
before the Job. For production, run:

```sh
kubectl delete job tracewarden-api-migrate -n tracewarden --ignore-not-found
kubectl apply -n tracewarden -f infrastructure/kubernetes/overlays/production/migration-job.yaml
kubectl wait -n tracewarden --for=condition=complete job/tracewarden-api-migrate --timeout=10m
kubectl apply -k infrastructure/kubernetes/overlays/production
```

Use the corresponding staging migration Job and namespace for staging. The
migration Job image must be the same API release image as the overlay. Do not
apply a new API image before its migration completes.

## Validation and known limits

Render the manifests before deployment:

```sh
kubectl kustomize infrastructure/kubernetes/overlays/staging
kubectl kustomize infrastructure/kubernetes/overlays/production
```

Then use server-side dry-run against a cluster with the required CRDs,
storage class, ingress controller, and policies. A local render does not prove
that the managed database, Redis, RWX volume, TLS, or CNI policy works. The
production overlay provides API/web/ingestion scaling, PodDisruptionBudgets,
and ingress routing; managed stateful services, certificate issuance, and
cluster storage remain operator responsibilities.
