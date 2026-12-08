# Operations

Runbooks for running TRACEWARDEN in production.

| Runbook                | When to use                                      |
| ---------------------- | ------------------------------------------------ |
| `deploy.md`            | Shipping a new version                           |
| `incident-response.md` | Something is broken and users are affected       |
| `on-call.md`           | You are the on-call responder                    |

Related: `infrastructure/deployment/README.md` (deploy commands),
`docs/security/security-policy.md` (vulnerability handling).

## Environments

- **local** - docker compose
- **staging** - Kubernetes overlay `staging`
- **production** - Kubernetes overlay `production`

## Key dashboards

- Grafana: API latency/error rate, miner response rate, validator weight
  submission, queue depth (Redis), ClickHouse ingest lag.
- Prometheus targets: see `infrastructure/monitoring/prometheus.yml`.
- Logs: Loki, queried from Grafana.
