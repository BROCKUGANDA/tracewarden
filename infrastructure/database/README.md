# Database

TRACEWARDEN uses three data stores, each for what it is best at:

| Store      | Role                                                        | Where             |
| ---------- | ----------------------------------------------------------- | ----------------- |
| PostgreSQL | Transactional state: tenants, API keys, findings, evaluations | `postgres:16`     |
| Redis      | Queue/cache: challenge dispatch, rate limits, short-lived sessions | `redis:7`        |
| ClickHouse | Analytical sink: raw traces/events, high-volume querying      | `clickhouse-server` |
| MinIO (S3) | Object storage: large trace payloads, miner responses, artifacts | `minio`           |

The docker-compose stack in `../docker` wires all four for local use.

## Schema management

Schema changes are tracked as ordered SQL migrations. Apply them in order and
never edit an applied migration; add a new one instead.

```
migrations/
  0001_init.sql
  0002_add_findings.sql
```

## Notes

- Connection strings come from the environment (`TRACEWARDEN_DATABASE_URL`,
  `TRACEWARDEN_REDIS_URL`, `TRACEWARDEN_CLICKHOUSE_URL`, `TRACEWARDEN_S3_ENDPOINT`),
  never from committed files.
- Local credentials in docker-compose are development-only defaults.
- Back up PostgreSQL and MinIO before any production migration; ClickHouse is
  rebuildable from the raw trace archive in MinIO.
