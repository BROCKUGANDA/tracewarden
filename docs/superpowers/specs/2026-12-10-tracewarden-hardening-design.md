# TRACEWARDEN Audit, Hardening, and Polish Design

**Date:** 2026-12-10  
**Status:** Revised design approved in conversation; corrected written-spec review pending  
**Scope:** Evidence-led audit and incremental hardening of the existing TRACEWARDEN repository

## Summary

Audit all product areas in the master brief, preserve working functionality and existing worktree changes, then harden verified defects in risk order. This pass is not a blank-slate rebuild and must not imply that missing modules or unavailable external integrations are complete. Each code change requires a focused regression test, meaningful validation, and an update to the gap/release record based on evidence.

## Goals

- Establish an implementation inventory: implemented, partial, missing, unsafe, or dependent on an external/deployment seam.
- Protect tenant boundaries and bound work at untrusted ingestion and network interfaces.
- Cover happy paths, malformed/oversized inputs, retries, duplicates, races, deadlines, and partial failures.
- Make the UI accurately distinguish live, simulated, stale, unavailable, and unknown data.
- Preserve the existing OBSIDIAN SIGNAL design system and avoid unrelated redesign.
- Reconcile task/security documentation with current source and test evidence without claiming unsupported production readiness.

## Non-goals

- Implement every deliverable in the broad product brief in one pass.
- Add new major subsystems solely to fill navigation (for example, an assistant, full intelligence graph, or external provider integrations) before confirming their current state and contracts.
- Treat local fixtures, adapters, synthetic activity, or miner agreement as live or verified evidence.
- Remove, reset, or overwrite pre-existing changes in the working tree.

## Initial evidence and audit targets

The following are confirmed code observations, not a complete repository inventory:

| Area | Evidence | Risk / design implication |
| --- | --- | --- |
| Ingestion identity and topology | `services/trace-ingestion/src/tracewarden_ingestion/api/app.py` resolves tenant from a request header (`_tenant`) and uses it for rate limiting; the standalone routes have no visible credential dependency. `Settings.host` defaults to `127.0.0.1`; the service is absent from current Compose/Kubernetes manifests. | Safe only as local-only today. A non-loopback deployment needs an authenticated private gateway; raw client `X-Tenant-Id` must never be authoritative. |
| Compressed input | `app.py` calls `zlib.decompress` for gzip/deflate and checks the decompressed body only later. | Compressed-body limits do not bound expanded memory. Decompress incrementally and stop at an explicit expanded-byte ceiling. |
| Resumable uploads | `services/trace-ingestion/src/tracewarden_ingestion/uploads.py` keeps sessions in an in-process map. `append` uses a lock, but `complete`, `get`, and `abort` do not consistently serialize state transitions. API upload routes do not consistently check session ownership. | Cross-tenant access and append/complete/abort/expiry races need an owner-bound state machine. The documented restart-recovery claim also needs either persisted metadata or an explicit limitation. |
| Submission lookups and indexes | `IngestionService.get_by_trace` indexes only by `trace_id`; `get_submission` and both HTTP status routes do not enforce a tenant. The in-memory LRU eviction uses the current request tenant while removing an evicted record’s idempotency index. | Same trace IDs can collide across tenants, status reads are globally addressable, and eviction can leave stale/replayed idempotency entries. Store owner identity and scope every lookup/index/eviction. |
| Idempotency durability | `IngestionService` stores idempotency and submission indexes in process-local maps and only writes a manifest artifact. | A gateway retry after process restart cannot rely on that map. The API database needs the authoritative tenant/key/fingerprint/trace association and unique constraint. |
| Trace-service integration | `services/api/tracewarden_api/routers/traces.py` authenticates and writes canonical traces to the API database; it does not call `trace-ingestion`. Existing infrastructure deploys neither the adapter service nor a gateway connection. | Add a separately authenticated adapter-ingestion route and internal service contract; the API database remains the UI-facing source of truth. |
| Deployment topology | `infrastructure/kubernetes/base` already contains API/web Deployments and Services plus a webhook worker; staging/production Kustomize overlays exist, and production HPA currently targets only API. No Kubernetes ingestion service, migration job, database/cache, or ingress resources are present. | Extend the existing Kustomize base/overlays rather than creating a parallel stack. PostgreSQL/Redis remain managed external services per the selected HA profile; add ingestion, migration, network, storage, and scaling resources. |
| Artifact storage for HA | `services/trace-ingestion/src/tracewarden_ingestion/storage.py` supports local filesystem and memory; `s3` is explicitly an unimplemented seam. | Use a shared RWX filesystem volume for the initial Kubernetes HA topology, harden concurrent atomic writes, and verify storage-class semantics. Do not configure the unsupported S3 backend. |
| Validator response limits | `services/validator-runtime/src/tracewarden_validator/dispatch.py` reads `response.content` before checking `max_response_bytes`. | The configured maximum currently rejects a large response after buffering; stream the response and stop when the cap is crossed. |
| Miner deadlines | `services/miner-runtime/src/tracewarden_miner/deadline.py` starts a daemon thread per analysis and abandons it after timeout; `http_app.py` invokes synchronous analysis from an async handler. | Timed-out work can accumulate and synchronous analysis blocks the event loop. Bound active and abandoned work, and keep the request loop responsive. |
| Trace detail UI | `apps/web/src/app/(workspace)/investigate/trace-explorer/trace-explorer-view.tsx` links non-demo IDs back to the same route and always renders `demoTrace` below the table. | Selecting a live row does not select/load its trace; detail must follow the selected ID and retain a visibly labelled demo fallback only when appropriate. |
| Dashboard activity | `apps/web/src/app/(workspace)/overview/command-center/page.tsx` labels the activity panel “Live feed” while rendering `ACTIVITY_FEED` fixtures. | Fixture activity must be labelled simulated/demo or replaced by a real endpoint-backed feed. |
| Webhook metric | `apps/web/src/lib/use-api.ts` maps `failure_count > 0` to 0% and otherwise 100% in `toWebhook`; `webhooks-view.tsx` displays the result as a success rate. | Failure presence is not a delivery-rate denominator. Show a rate only when the API supplies attempted and successful counts; otherwise display unavailable. The displayed event catalog also needs comparison with the backend catalog. |
| Operational records | `docs/security/remediation-register.md` retains deployment items R-2/R-3/R-4/R-10 as in progress and R-9 as an accepted single-replica constraint. The task register contains historical test totals from different passes. | Separate code fixes from release prerequisites and refresh counts/statuses only after rerunning the named checks. |

## Architecture and trust decisions

1. **One end-user identity authority.** The central API validates user/API credentials and resolves organization/workspace/tenant scope. It sends a request to the private ingestion service signed with HMAC over method, path, API-derived tenant, timestamp, nonce, and exact body digest. The service uses the verified tenant and ignores unsigned client tenant headers. Shared secret configuration is mandatory for non-loopback deployment; health probes expose no tenant data.
2. **One durable trace source of truth.** The internal service constructs a complete core `Trace` from its normalized events and trace metadata (the stored artifact’s `trace` field is only a summary), and returns it with redaction/quarantine/artifact metadata. The API validates the shared core model and persists trace/events through its existing database path; the frontend continues reading from that database. The API verifies the internal response digest/signature, and the internal artifact is not a substitute for API authorization or trace persistence.
3. **Retry-safe API gateway.** Add a database record keyed uniquely by tenant and idempotency key, carrying a request fingerprint and resulting trace reference. Same-key/same-request retries return the existing trace; same-key/different-request conflicts. The fingerprint covers adapter, payload, trace/schema/classification/source, and project/environment scope. A database uniqueness constraint arbitrates concurrent requests across API replicas.
4. **Tenant-bound upload lifecycle.** An upload session has an owner and explicit state transitions (`open`, `completing`, `completed`, `aborted`, `expired`). Status, append, complete, abort, and cleanup operations authorize against that owner. Foreign sessions return the same not-found behavior as unknown IDs. Concurrent transitions must have one deterministic winner and leave no partial/orphaned chunks.
5. **Bounded reads and work.** Enforce both compressed request limits and expanded/decompressed limits while streaming. Stream validator responses and stop at the byte ceiling without buffering the excess body. Preserve deadline and timeout behavior while capping concurrency, including workers that continue after a caller times out.
6. **Production HA deployment.** Keep the existing Compose stacks and extend the already-present Kustomize API/web/webhook-worker stack with trace-ingestion, an API migration job, ingress/TLS resources or a documented ingress-controller contract, network policies, and persistent artifact storage. Extend production scaling/disruption/topology policies to the API, web, and synchronous adapter-ingestion path (at least two replicas). PostgreSQL and Redis are managed external services configured through Kubernetes Secrets; Redis is shared by API rate limiting and ingestion replay protection. A shared RWX persistent volume backs the current filesystem artifact store. Do not configure the unimplemented S3 backend. The resumable-upload/status API remains private and is not exposed through the public gateway in this topology until session metadata and transitions are shared/durable; this deployment does not claim that path is HA. HMAC authenticates internal traffic but does not encrypt it; production must use TLS/service-mesh encryption and network policy.
7. **Durability claims.** Do not claim resumable-upload state survives restarts unless session metadata is persisted and tested. If current storage/deployment cannot provide required durability or cross-replica coordination, label the limitation and keep that mode out of production claims.
8. **UI provenance.** Live, simulated, stale, unavailable, unknown, and permission-denied are distinct states. Never substitute zero or a positive status for missing backend fields. Every visible control must work, or be visibly disabled/labelled as a preview with a reason.

## Implementation sequence

### Phase 0 — Baseline and inventory

- Record the current worktree state and preserve all existing staged, unstaged, and untracked content.
- Run the existing relevant suites/build/type checks before fixes; record exact commands and results.
- Inventory master-brief areas against routes, service contracts, tests, docs, and deployment configuration. Treat historical status text as a lead, not proof.
- Rank findings by impact, exposure, confidence, and whether a deployment dependency blocks resolution.

### Phase 1 — Ingestion boundary and upload correctness

- Add the authenticated API adapter-ingestion route and bounded internal HTTP client; sign the exact internal request and make all ingestion HTTP routes require trusted auth outside local-only mode.
- Scope service status/submission indexes by tenant; fix tenant collisions and LRU idempotency eviction; add API-database idempotency records for retries/races across API replicas.
- Return normalized canonical traces only over the internal authenticated response; validate and persist them through the existing API DB path, including project/environment tenant checks and quota/metering/audit behavior.
- Add the service to the existing local and production Compose stacks. Extend the existing Kubernetes base and overlays with ingestion resources, API migration job, internal services, network policies, persistent RWX artifacts, and managed DB/Redis configuration; extend existing API/web scaling with ingestion HA, health/resource/security settings, and documented ingress/TLS prerequisites. Keep resumable-upload/status routes off the public HA gateway until their state is shared.
- Add incremental decompression limits and verify malformed, truncated, and expansion-heavy inputs fail safely.
- Make upload lifecycle transitions atomic and tenant-bound; define and test durability behavior rather than promising unsupported restart recovery.
- Retain same-tenant idempotency behavior and test concurrent same-key replay and payload mismatch.

### Phase 2 — Runtime resource bounds

- Enforce validator response byte limits during streaming and preserve bounded target concurrency/order.
- Make miner analysis nonblocking to the async request loop and impose an aggregate cap on active work, including timed-out analyzers that continue.
- Define clear overload/timeout outcomes and test that later healthy work still completes.

### Phase 3 — UI correctness and polish

- Make trace selection load the selected record and actual available detail; correctly represent no-detail and not-found states.
- Correct webhook rate semantics and backend event-catalog display.
- Label fixture activity and other synthetic values; render unknown/unavailable data without fabricated metrics.
- Audit controls, loading/empty/error/offline/permission states, keyboard/focus behavior, reduced motion, and responsive layouts on affected pages.

### Phase 4 — Audit closure and release records

- Reconcile implementation inventory, test totals, security register, task register, and deployment documentation.
- Keep external egress, shared Redis/quotas, encryption-key provisioning, database/RLS, and multi-replica requirements explicit where they remain unverified.
- Do not close a finding without a named test, code path, or deployment evidence.

## Test and verification strategy

- For a reproducible defect, add a test that demonstrates the defect before the fix, then rerun it after the fix.
- Use barriers, controlled transports, and explicit synchronization to make concurrency tests deterministic; avoid timing-only race assertions.
- Gateway cases: user authentication/role/quota enforcement; exact-body HMAC; tampered tenant/body/path, stale timestamp and replay rejection across service replicas via shared Redis; bounded upstream timeout/response; normalized-to-DB persistence; no partial writes on adapter/upstream/DB failure; same-key replay, changed-payload conflict, distinct-key trace collision, and deterministic concurrent API-replica arbitration.
- Ingestion cases: tenant-scoped status/submission lookups and indexes; cross-tenant trace/upload reads and writes; compressed and expanded byte boundaries; invalid/truncated encoding; duplicate/idempotency replay and conflict; append-versus-complete, append-versus-abort, concurrent completion, expiry cleanup, and retry after failure.
- Validator cases: known-length and chunked responses at/over the cap, early termination, timeout, transport failure, ordering, and maximum simultaneous requests.
- Miner cases: async endpoint remains responsive during slow analysis; timeout; analyzer exception; concurrency saturation; timed-out work does not permit unbounded thread growth; healthy request after saturation clears.
- Web cases: mapper contract for absent/zero/real counts, source labels for live versus fixture data, selected-trace navigation/detail, loading/empty/error/offline/permission-denied rendering, and keyboard/focus/reduced-motion behavior.
- Run focused tests after each slice and the relevant full suites, TypeScript checks, and web build/E2E when the environment supports them. Do not skip, weaken, or disable existing tests. Report unavailable services/browser/network dependencies instead of simulating a pass.

## Acceptance criteria

- The repository inventory covers all requested product areas and calls out code status separately from external/deployment seams.
- Accepted fixes have regression coverage for happy paths and named negative/race/edge paths, and the relevant checks pass.
- The authenticated API is the only external entry to synchronous adapter ingestion; the internal service trusts only a valid signed assertion, authenticates its response, and scopes all status/data operations by tenant.
- Adapter-normalized traces are visible through existing API trace reads after validated persistence; API tenant/key idempotency handles concurrent retries and changed-payload conflicts.
- Resource caps act before unbounded allocation; concurrent upload transitions are deterministic.
- Runtime timeouts and response caps cannot create unbounded work or memory growth under the supported topology.
- UI measurements and activity are sourced or labelled honestly; trace selection shows the selected trace; missing data is not fabricated.
- Documentation reflects verified results and retains explicit unresolved blockers. No claim is made that the entire master brief is complete.
- Existing user worktree changes remain intact; no commit is created unless explicitly requested.

## Risks and open implementation details

- Production ingress/TLS/network-policy details must be verified before release; the HMAC request/response-signing contract is fixed by this design.
- Existing Kubernetes API/web resources are extended with ingestion and migration resources; production scaling covers API/web/ingestion, managed database/cache and ingress/TLS prerequisites are explicit, and the RWX artifact storage behavior is validated for the target cluster.
- Resumable-upload/status paths are not presented as HA or exposed by the API gateway until they use shared durable session state and distributed transition coordination.
- Shared upload metadata and rate-limit/quota behavior across replicas require an appropriate durable/shared backend; the current local process state is not sufficient evidence of that capability.
- Production inter-service TLS/service-mesh configuration is an operational prerequisite; HMAC alone does not provide confidentiality.
- Python cannot safely terminate arbitrary analyzer threads. The implementation must cap outstanding work and define overload/recovery behavior rather than promise hard cancellation.
- Frontend live-data availability differs by endpoint; an absent route must be recorded as a product/API gap, not hidden behind fixture data.
- The complete product inventory and current test baseline remain to be established in Phase 0; this spec records initial confirmed findings only.