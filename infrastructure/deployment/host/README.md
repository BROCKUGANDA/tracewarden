# Single-host deployment (57.130.80.158)

The release host runs the lean TRACEWARDEN stack as its own Docker Compose
project, alongside other workloads on the machine. All state lives on the
1.7T block volume mounted at `/mnt/data` (the root disk is a separate,
fully committed disk owned by other services - do not write there).

## Layout

| Piece        | Where on the host                              |
| ------------ | ---------------------------------------------- |
| Source       | `/mnt/data/tracewarden`                        |
| Compose      | `infrastructure/deployment/host/docker-compose.prod.yml` |
| Host env     | `/mnt/data/tracewarden/.env` (mode 600, never committed) |
| Data         | named volumes `tracewarden_postgres-data`, `tracewarden_redis-data`, `tracewarden_ingestion-data` |

Loopback-bound ports (the host's existing TLS reverse proxy must be the only
public entry point):

| Service | Host port | Notes |
| ------- | --------- | ----- |
| API     | 8000      | bound to `127.0.0.1`; `/healthz` reports the deployed version |
| Web     | 3102      | bound to `127.0.0.1`; Next.js API proxy and encrypted session run server-side |

Postgres and Redis are internal to the compose network (the host's 5432/6379
belong to other stacks). The trace-ingestion HTTPS service is internal-only on
the Compose network, uses authenticated Redis database 1 for replay protection,
and stores artifacts in its own named volume. ClickHouse, MinIO, the
observability stack and the chain-facing miner/validator runtimes are
intentionally absent here. Configure the external reverse proxy for HTTPS and
the configured `TRACEWARDEN_PUBLIC_APP_URL`/`TRACEWARDEN_CORS_ORIGINS`; this
Compose file does not itself terminate public TLS.
Redis requires the host-only `REDIS_PASSWORD` value; generate it as hex so it
can be embedded safely in the internal connection URL. The external reverse
proxy must target only the loopback-bound API and web ports; do not expose
8000, 3102, or ingestion port 8095 directly. API liveness uses
`/healthz`; readiness at `/readyz` also checks Redis.

## First deployment (manual, no git remote yet)

```sh
ssh -i ~/.ssh/work ubuntu@57.130.80.158
cd /mnt/data/tracewarden
cat > .env <<'ENV'
POSTGRES_PASSWORD=<generate: openssl rand -hex 24>
REDIS_PASSWORD=<generate: openssl rand -hex 24>
TRACEWARDEN_API_KEY=<generate: openssl rand -hex 24>
TRACEWARDEN_API_URL=http://api:8000
TRACEWARDEN_WEB_SESSION_SECRET=<generate: openssl rand -hex 32>
TRACEWARDEN_DEMO_API_KEY=<from: python -m tracewarden_api.commercial.seed --demo>
TRACEWARDEN_WEBHOOK_SECRET_ENCRYPTION_KEY=<generate: openssl rand -hex 32>
TRACEWARDEN_WEBHOOK_SIGNING_SECRET=<generate: openssl rand -hex 32>
TRACEWARDEN_PUBLIC_APP_URL=https://tracewarden.example.com
TRACEWARDEN_CORS_ORIGINS=https://tracewarden.example.com
TRACEWARDEN_TRACE_INGESTION_INTERNAL_SECRET=<generate: openssl rand -hex 32>
TRACEWARDEN_INGESTION_CA_FILE=/mnt/data/tracewarden/secrets/ingestion/ca.crt
TRACEWARDEN_INGESTION_TLS_DIR=/mnt/data/tracewarden/secrets/ingestion
TRACEWARDEN_VERSION=<version>
ENV
chmod 600 .env
docker compose -p tracewarden \
  --env-file /mnt/data/tracewarden/.env \
  --project-directory /mnt/data/tracewarden \
  -f infrastructure/deployment/host/docker-compose.prod.yml up -d --build
```

`--env-file` and `--project-directory` are required on this host: Compose V2
loads `.env` and resolves build contexts against the compose file's own
directory otherwise.

Before starting the stack, provision the mounted TLS directory with a
certificate/key whose certificate includes `DNS:trace-ingestion` and a
matching `ca.crt`. The API trusts only that CA; the ingestion service binds
to all container interfaces only with the HMAC secret, shared Redis replay
store, and TLS files configured. Keep these files and `.env` outside the
repository. The ingestion image runs as UID/GID `10001`; grant that group
read-only access to `tls.key` (for example `root:10001`, mode `0640`) and
make `tls.crt`/`ca.crt` readable. Do not publish port 8095.

Verify promotion:

```sh
curl -s http://127.0.0.1:8000/healthz       # {"status":"ok","version":"<version>"}
curl -sI http://127.0.0.1:3102              # 200; public HTTPS is handled by the external proxy
```

### Host quirks baked into the images

- `ghcr.io` anonymous pulls are denied from this host, so the Dockerfiles
  install `uv` from PyPI instead of `COPY --from=ghcr.io/astral-sh/uv`.
- Bun resolves each workspace's dependencies into that workspace's own
  `node_modules` (not hoisted), so `web.Dockerfile` copies every workspace
  tree into the build and runtime stages and runs `next start` directly —
  the `output: "standalone"` bundle is unusable with bun-style symlinks.
- The API image runs uvicorn through `uv run --project services/api` so the
  venv carries the `postgres` extra (psycopg 3); the prod URL uses the
  `postgresql+psycopg://` scheme because a bare `postgresql://` makes
  SQLAlchemy import psycopg2, which is not installed.
- The API requires authenticated Redis for shared credential and tenant quotas.
  The webhook worker sets the API-only rate limit to zero and does not receive
  the Redis credential.

## Promotion path

- **Now (manual):** sync source, bump `TRACEWARDEN_VERSION` in `.env`,
  `up -d --build`, check `/healthz`.
- **Once the repo is pushed to GitHub:** `scripts/release.sh` tags a version;
  `.github/workflows/release.yml` runs the test gate, builds the four images
  into GHCR (version + sha tags), SSH-deploys the exact image digests, and
  verifies `/healthz` reports the promoted version before declaring success.
  Rollback = re-run the deploy job for an older tag. Set the repository
  secrets listed in that workflow's header once.
