# TRACEWARDEN Implementation Plan

**Design:** `docs/superpowers/specs/2026-12-13-tracewarden-mainnet-and-notifications-design.md` (user-approved)

## Phase 0 — Preserve and baseline

- Recheck Git status before each edit; retain every pre-existing change, especially validator/miner authentication, API configuration/tests, and market-liquidity files.
- Build a focused test plan that never submits a live mainnet or devnet transaction. Avoid existing live `test_bittensor_live_devnet_weight_submission` tests in ordinary validation.

## Phase 1 — Guard Bittensor writes

- Make validator scoring/evaluation non-writing by default; require `--submit` and a typed network/netuid/action confirmation for non-local weight writes.
- Preserve local simulation behavior and the existing `--no-submit` option if practical.
- Repair the pending `__main__.py` auth-signer placement/import ordering without dropping the user’s intended signer integration.
- Add fake-chain tests for default no-write, explicit confirmation, cancel/mismatch, `--no-submit`, and local behavior.
- Reconcile CLI/help and operator docs. Do not execute registration, emission, or weight transactions.

## Phase 2 — Notification preferences and safe delivery

- Add tenant/user-scoped preference storage, migration, API endpoints, and web persistence for the existing notification settings.
- Remove hardcoded owner addresses/BCC; keep recipient/from/reply-to values deployment-configured and secrets server-only.
- Remove API-key material from provisioning email and replace it with secure in-app credential reveal/rotation guidance.
- Route per-user and redacted owner events without leaking tenant data. Add durable outbox state/retry using existing delivery patterns, with idempotent tests.
- Extend API/frontend tests for persistence, authorization, tenant isolation, mandatory notices, and safe email rendering.

## Phase 3 — Mainnet-readiness status and markets

- Use the existing Bittensor adapter for source-labeled subnet/registration/weight reads; add missing Alpha/pool state only through verified official chain reads and report unavailable when the subnet/pool is absent.
- Keep SAMU metadata separate from Alpha. Treat documented Hotkeyswap addresses as unverified until chain code/factory/router/token relationships are checked. Do not create pools, broadcast deployment, or trade.
- Review existing Foundry build, test, static-analysis, and deployment-chain guards; never run a broadcast command.

## Phase 4 — Reconcile and verify

- Update contradictory Bittensor docs and email/market runbooks with the implemented behavior and external launch gates.
- Run focused Python unit tests, API/web tests, and Foundry build/tests that do not broadcast or invoke live chain writes; run Snyk scanning only if its tool is available.
- Report external prerequisites clearly: Resend key and verified domain, confirmed DEX/addresses, funded operator wallet, independent audit, multisig, and legal review.

## Stop conditions

- Do not overwrite or stage another owner’s pending changes.
- Stop before any live registration, emission/weight write, contract deployment, liquidity contribution, or exchange submission.
- Do not claim independent audit, production launch, listing, price, or financial return based on local code/tests.
