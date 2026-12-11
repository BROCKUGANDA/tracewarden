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
| Data         | named volumes `tracewarden_postgres-data`, `tracewarden_redis-data` |

Exposed ports (chosen to avoid the workloads already bound on the host):

| Service | Host port | Notes |
| ------- | --------- | ----- |
| API     | 8000      | `/healthz` reports the deployed version |
| Web     | 3102      | Next.js dashboard; API proxy and encrypted session run server-side |

Postgres and Redis are internal to the compose network (the host's 5432/6379
belong to other stacks). ClickHouse, MinIO, the observability stack and the
chain-facing miner/validator runtimes are intentionally absent here.
Redis requires the host-only `REDIS_PASSWORD` value; generate it as hex so it
can be embedded safely in the internal connection URL. API liveness uses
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
TRACEWARDEN_WEBHOOK_SECRET_ENCRYPTION_KEY=<generate: openssl rand -hex 32>
TRACEWARDEN_WEBHOOK_SIGNING_SECRET=<generate: openssl rand -hex 32>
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

Verify promotion:

```sh
curl -s http://57.130.80.158:8000/healthz   # {"status":"ok","version":"<version>"}
curl -sI http://57.130.80.158:3102          # 200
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
