# TRACEWARDEN Master-Brief Gap Inventory

**Snapshot date:** 2026-12-13  
**Scope:** Repository evidence for all 26 numbered sections of the TRACEWARDEN master build brief. This is a capability inventory, not a production-readiness certification or a line-by-line disposition of every nested acceptance bullet.

## Status meanings

- **Implemented (bounded):** A working code path and local tests exist for the named slice; this does not imply full master-brief coverage or production operation.
- **Partial:** A meaningful slice exists, but one or more major requirements remain absent, disconnected, or unverified.
- **Missing:** No implemented capability for the named requirement was found in the reviewed source.
- **External verification:** Repository configuration exists, but the live infrastructure or external service was not available to verify.

## Runtime and deployment evidence

| Check | Result | What it proves / does not prove |
| --- | --- | --- |
| `https://tracewarden.aiazimara.com` | HTTP 200; `Strict-Transport-Security: max-age=63072000; includeSubDomains; preload`; HTTPS certificate validation succeeded from this host. | Verifies the current public Render-facing web endpoint, not the separate Kubernetes ingress or its placeholder host/Secret. |
| `https://tracewarden-api.onrender.com/healthz` | HTTP 200. | Verifies the public API health route responds; it is not a full deployment inventory. |
| `https://tracewarden-api.onrender.com/readyz` | HTTP 200; body reports `status=ok`, `database=ok`, and `rate_limiter=ok`. | Confirms the running API can reach its configured database and rate limiter at check time; does not identify the resource plan, prove backups/HA, or expose the actual Render environment configuration. |
| `render.yaml` | Declares Render PostgreSQL and Key Value resources, both `plan: free`; API and web services are declared, but no trace-ingestion service or adapter-gateway settings are declared. | Blueprint intent only. Render CLI/MCP access was unavailable, so current resource IDs, deploy commit, plan overrides, backups, and out-of-band environment variables were not inspected. |
| Kubernetes configuration | Kustomize base/overlays include API, web, webhook worker, private trace-ingestion service, migration job, ingress, policies, and an RWX PVC. Production references managed PostgreSQL/Redis Secrets and `StorageClass` `tracewarden-rwx`; TLS host and Secret are deployment inputs. | Manifests do not provision the managed services, ingress controller, certificate, network-policy controller, metrics API, or RWX storage class. `kubectl` and `kustomize` are absent, and `minikube status` reports no profile; local render, server dry-run, TLS, managed-service reachability, and shared-volume behavior were not verified. |

## Section-by-section inventory

| # | Master-brief area | Status | Evidence and remaining gap |
| --- | --- | --- | --- |
| 1 | Mission and product scope | Partial | The API, trace-ingestion, evidence, validator, and remediation services cover parts of the proposed lifecycle. A complete integrated, independently verified lifecycle is not demonstrated as one release-gated workflow. |
| 2 | Product north star | Partial | Trace submission, analysis, evidence checks, reports, and policy replay have code paths. Independent live miner consensus, end-to-end remediation proof, and a production assurance chain are not established by the current runtime checks. |
| 3 | OBSIDIAN SIGNAL design system | Partial | Shared design-system package, themed app shell, and 3D investigation/network components exist. Systematic accessibility, responsive, reduced-motion, and component-state acceptance across all pages is not evidenced. |
| 4 | Information architecture | Partial | Workspace routes cover many named areas, but route presence is not feature completeness. Network, threat-intelligence, remediation, and developer surfaces include preview/demo or incomplete API-backed workflows. |
| 5 | Core functional capabilities | Partial | **Registry:** tenant-scoped agent CRUD and observed/declared tool summaries exist; runtime attestation and signed deployment identity do not. **Ingestion:** signed API-to-ingestion gateway, canonical trace persistence, and durable API idempotency exist; S3 is unsupported, and upload session metadata remains process-local. **Threat/evidence:** deterministic checks and versioned evidence verification exist; the full 20-family detection coverage, independent reproduction, and calibrated production confidence are not evidenced. **Miner/validator:** runtimes, scoring, and chain adapters exist; production subnet operation and all robustness/collusion controls are not demonstrated. |
| 6 | Warden Intelligence Assistant | Missing | No contextual, permission-scoped assistant with evidence citations and audited tool calls was found. |
| 7 | Policy Lab and remediation | Partial | `services/api/tracewarden_api/routers/policies.py` provides basic tenant-scoped policy CRUD. `services/remediation-sandbox` provides deterministic, production-target-rejecting replay, but it is a separate service; integrated policy versioning, approval/publish/rollback workflow and impact coverage are incomplete. |
| 8 | Benchmark Exchange | Partial | `services/benchmark-foundry` generates deterministic, versioned scenarios with hidden splits; API routes support dataset/version creation and publishing. Evaluation-run orchestration, research submissions, disputes, independent review, and full holdout governance are not evidenced as a complete exchange. |
| 9 | Agent Security Intelligence Graph | Partial | `apps/web/src/components/trace/agent-graph.tsx` renders a trace-level graph. A temporal, provenance-bearing cross-investigation graph spanning identities, policies, findings, benchmarks, miners, and validators was not found. |
| 10 | Enterprise and developer integrations | Partial | TypeScript/Python SDKs, structured JSON and OTLP/JSON adapters, API credentials, and signed webhook delivery code exist. All named framework/provider/IdP/SIEM/SOAR integrations are not implemented or live-verified; OIDC exchange is not wired into web session creation. |
| 11 | Technical architecture | Partial | Modular FastAPI services and PostgreSQL/Redis adapters are present. Durable event streaming/workflow orchestration is not evidenced; ClickHouse is an optional adapter, and object storage/S3 is not implemented. |
| 12 | API and data contracts | Partial | Versioned Pydantic/TypeScript models and generated OpenAPI exist, including traces, agents, findings, benchmarks, policies, reports, billing, and webhooks. Not every master-brief API has a complete authorization, idempotency, pagination, rate-limit, and error contract; deployment-specific adapter configuration remains unverified. |
| 13 | Data model and multi-tenancy | Partial | Tenant-owned relational records, API tenant filtering, and cross-tenant tests exist. PostgreSQL row-level security, production migration state, backup/restore, retention, and deletion drills are not established by the public readiness response. |
| 14 | Security and privacy | Partial | HMAC internal ingestion auth, redaction, API credential scopes, same-origin web sessions, audit logging, request limits, and shared Redis quotas exist. Database RLS, external security assessment, production egress/key-rotation evidence, and several runtime resource-bound findings remain open. |
| 15 | Performance and reliability | Partial | Request limits, Redis rate limiting, retry/timeout behavior, and some concurrency bounds exist. Validator response bytes are currently checked after the response body is buffered; miner timeout work can outlive the request without an aggregate cap, and sync analysis can block its async handler. Production load/failure drills and SLO evidence are absent. |
| 16 | 3D, motion, and interaction | Partial | A 3D network/trace experience and documented fallback exist. Large-graph budgets, synchronized forensic interactions, and accessibility behavior across the full interface have not been comprehensively verified. |
| 17 | Command center and workflows | Partial | Navigation, session-aware access, API-backed hooks, and some search/filter actions exist. A release-gated audit that every visible action, command palette action, saved workspace, and export works against live data is incomplete. |
| 18 | Reporting and assurance | Partial | Tenant-scoped JSON/PDF trace reports include timeline, finding state, digest metadata, limitations, and audit events. Compliance mappings, signed attestations, policy/replay evidence integration, and permission-specific redaction coverage remain incomplete. |
| 19 | Commercial product and business model | Partial | Plans, entitlements, metering, and payment-provider abstractions exist. Production payment credentials are deployment inputs; no verified customer, pricing validation, revenue, or commercial adoption is claimed. |
| 20 | Transparency center | Missing | Methodology and limitation documentation exists, but no public transparency center with dated, sample-sized, reproducible performance and concentration metrics was found. |
| 21 | Testing and acceptance | Partial | Broad unit/property/API/runtime suites exist, and the latest reported implementation checks passed for API, ingestion, miner, web typecheck, and web build. A single browser-driven full lifecycle plus production K8s, external-service, load, and security acceptance run is not evidenced. |
| 22 | Implementation sequence | Partial | Services have been delivered incrementally, but the graph, assistant, integrated Policy Lab, full external storage, and production release gates remain incomplete. |
| 23 | Hackathon execution and judging | Partial | Deterministic demo scenarios and a demo script exist. A current, reproducible testnet lifecycle and the complete architecture/data-flow/test-report/video/deck package are not verified in this snapshot. |
| 24 | Required deliverables | Partial | Frontend, API, data model, ingestion, evidence, runtimes, benchmark tooling, reports, and deployment documentation exist. The assistant, full intelligence graph, production S3/shared upload state, complete enterprise integrations, and validated deployment package are missing or incomplete. |
| 25 | Non-negotiable engineering rules | Partial | Several controls enforce evidence provenance, tenant checks, and explicit simulation/live states. The full audit found misleading historical documentation and gaps in runtime resource bounds; every UI control and integration is not yet verified. |
| 26 | Implementing-agent execution instructions | Partial | The repository and approved hardening design are being audited against implementation evidence. The inventory is now mapped at all 26 section headings, but nested bullet-by-bullet traceability and all release checks remain open. |

## Confirmed storage and upload constraints

- `services/trace-ingestion/src/tracewarden_ingestion/storage.py` implements `LocalFilesystemStorage` and `MemoryStorage`. `build_storage()` explicitly raises for `storage_backend="s3"`; the S3-compatible backend is not implemented.
- Kubernetes config uses the filesystem backend on a PVC. Its `ReadWriteMany`, same-filesystem atomic rename, capacity, and cross-pod semantics require an actual storage class/cluster test; a YAML claim does not prove those properties.
- `services/trace-ingestion/src/tracewarden_ingestion/uploads.py` keeps upload-session metadata in `UploadManager._sessions` under a process-local lock. Persisting chunk bytes does not make sessions survive restarts or coordinate across replicas.
- The API gateway currently forwards synchronous adapter ingestion only; the resumable upload/status operations are not exposed through the public gateway. Keep them private and out of HA claims until shared durable metadata and distributed state transitions exist.
- The current `render.yaml` does not declare the ingestion service or its API-to-service settings. The live API readiness check does not reveal whether those settings were supplied out of band; adapter ingestion through Render remains unverified.

## Highest-priority follow-ups

1. **Deployment verification:** provision/identify the Kubernetes managed PostgreSQL and Redis services, `tracewarden-rwx` storage class, ingress controller, TLS Secrets, network-policy controller, and metrics API; run both Kustomize renders and server-side dry-runs; then verify migration, API readiness, ingress certificate, and a cross-pod artifact read/atomic-write test. Do not equate the working Render endpoints with Kubernetes readiness.
2. **Upload durability decision:** keep resumable upload endpoints private. Before exposing or scaling them, choose and implement a durable shared metadata/state backend with atomic owner-bound transitions, restart recovery, and cross-replica tests. Current accepted deployment design does not select S3; RWX only addresses artifact files, not session metadata.
3. **S3 decision:** implement an S3-compatible `StorageBackend` only if an object-storage deployment is selected; add contract tests for overwrite/idempotency, integrity, tenant prefixes, failures, and retry behavior. Until then, keep S3 explicitly unsupported and do not set it as a deployment value.
4. **Runtime resource bounds:** stream and stop validator responses at the configured byte ceiling; cap miner analyses that outlive deadlines and prevent synchronous analysis from blocking the async request loop.
5. **Product gaps:** prioritize the missing contextual assistant and cross-investigation intelligence graph, then integrate policy simulation/replay and benchmark runs with real API-backed UI states.
6. **Documentation/release evidence:** treat `docs/planning/task-register.md` and `docs/security/security-review.md` historical claims as needing reconciliation; this snapshot is the current section-level inventory, not proof that all nested master-brief requirements are complete.

## Current worktree caveat

The inventory was prepared while unrelated subnet API/UI work was already modified or untracked in the working tree. Those files were not edited by this audit and should not be treated as a released capability until reviewed and committed separately.

## Evidence index

- API route registration: `services/api/tracewarden_api/routers/__init__.py`
- Adapter gateway and persistence: `services/api/tracewarden_api/routers/traces.py`, `services/api/tracewarden_api/services/ingestion_gateway.py`, `services/api/tracewarden_api/services/trace_ingestion_idempotency.py`
- Ingestion auth, storage, and upload state: `services/trace-ingestion/src/tracewarden_ingestion/internal_auth.py`, `services/trace-ingestion/src/tracewarden_ingestion/storage.py`, `services/trace-ingestion/src/tracewarden_ingestion/uploads.py`
- Benchmark, evidence, replay: `services/benchmark-foundry/README.md`, `services/evidence-verification/README.md`, `services/remediation-sandbox/README.md`
- Deployment prerequisites: `render.yaml`, `infrastructure/kubernetes/README.md`, `infrastructure/kubernetes/base/trace-ingestion-deployment.yaml`, `infrastructure/kubernetes/overlays/production/ingress.yaml`
- Existing inventory and security records: `docs/planning/task-register.md`, `docs/security/security-review.md`, `docs/security/remediation-register.md`
