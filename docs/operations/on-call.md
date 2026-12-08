# Runbook: on-call

## Expectations

- Acknowledge pages within **10 minutes**.
- You are not expected to fix everything alone; you are expected to triage,
  mitigate if possible, and escalate.
- Hand off cleanly at shift change: open incidents, their status, and the
  next action.

## Your first 15 minutes

1. Acknowledge the page.
2. Open the dashboards (Grafana: API, subnet, storage).
3. Decide severity (`incident-response.md`).
4. For SEV1/SEV2, declare the incident and name an IC (you, if no one else
   has).
5. Start the timeline: timestamps, observations, actions.

## Useful commands

```sh
kubectl -n tracewarden get pods
kubectl -n tracewarden describe pod <pod>
kubectl -n tracewarden logs deploy/tracewarden-api --tail=200 -f
kubectl -n tracewarden rollout undo deploy/tracewarden-api
```

Redis queue depth and ClickHouse lag are visible in Grafana; query Loki for
application errors by `request_id`.

## Escalation

| Situation                       | Escalate to            |
| ------------------------------- | ---------------------- |
| Data loss / suspected breach    | Security owner + IC    |
| Chain / wallet issues           | Subnet owner           |
| Infrastructure capacity         | Infra owner            |
| Unknown / need a decision      | Engineering lead       |

## Do not

- Do not `kubectl delete` stateful resources (Postgres, ClickHouse, MinIO)
  during an incident.
- Do not set weights manually to "fix" a scoring issue; investigate.
- Do not go dark: post updates even when the update is "still investigating".

## Handoff template

```
Shift: <window>
Open incidents: <SEVx title - status - next action - owner>
Watching: <things that might page soon>
Context: <links to dashboards, threads, deploys>
```
