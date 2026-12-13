# TRACEWARDEN Mainnet, Markets, and Email Design

**Date:** 2026-12-13  
**Status:** Approved in design discussion; written-spec review pending  
**Scope:** Parallel readiness work for Bittensor operations, Alpha/SAMU market visibility, and transactional email

## Summary

Deliver three separately releasable tracks that share verified status and confirmed event notifications without coupling wallet signing, token-market activity, and customer messaging. The project already has a Bittensor v11 adapter and partial Resend delivery, but its CLI can submit weights during a normal network run, notification settings are simulated, and current documentation disagrees about adapter completeness. The SAMU ERC-20 and fixed-rate swap are separate from Bittensor subnet Alpha and are not an audited public-market deployment.

This design prepares operator-controlled mainnet workflows and verified market visibility. It does **not** authorize or perform a mainnet transaction, deploy a contract, fund liquidity, obtain an exchange listing, provide an independent audit, or guarantee a token price, return, or subnet emission income.

## Approved decisions

- Deliver the Bittensor, asset-market, and email workstreams in parallel but with separate implementation boundaries and release gates.
- Keep chain signing in an operator-run CLI and Bittensor wallet; never sign in the API or browser.
- Support a guarded subnet registration/start workflow in code, but do not submit any live registration, emission, or weight transaction in this session.
- Treat the native Bittensor subnet Alpha/TAO market and the SAMU EVM token as different assets.
- Begin market work with verified read-only status and readiness information. Defer swaps and liquidity actions until the DEX venue and deployed addresses are independently verified and reviewed. Treat centralized-exchange listing as an external application process.
- Persist user notification preferences and deliver confirmed transactional events through Resend; do not email credentials or wallet material.
- Preserve all pre-existing worktree changes. Review current changes before editing shared files.

## Existing state and gaps

- `BittensorChainClient` already reads metagraph, registration, and weight data and submits validator weights through the Bittensor v11 intent/policy path. The validator CLI currently submits weights by default in non-local mode unless `--no-submit` is passed. The adapter does not provide the requested owner subnet-registration, activation, or emission-control workflow.
- The setup guide reports no TRACEWARDEN mainnet subnet at its last audit and records a live registration-cost snapshot. That amount and any wallet balance are time-sensitive and must never be treated as a current quote. A registered mainnet subnet and wallet funding remain operator prerequisites.
- `GammaServiceClient` concerns Bittensor Gamma service payments and service listings; it is not the Dynamic TAO subnet Alpha market. Alpha market state must come from Bittensor's native subnet-token/liquidity data.
- `docs/PRD.md` and `docs/validator-deployment-guide.md` still describe the Bittensor adapter as unimplemented, contradicting source and the setup/task-register docs. Reconcile them against code and tests.
- Resend templates already cover some account, credential, access, invitation, billing, and subscription events. `apps/web/.../settings/notifications/page.tsx` currently labels local toggle state as simulated; there is no persisted user preference workflow. Current sending uses a worker thread and does not provide a durable outbox/retry guarantee.
- The provisioning template currently includes a credential in an email. Replace secret delivery with a secure in-app reveal/rotation flow and send only a notification.
- `SamuraiToken.sol` defines a fixed one-billion SAMU supply; `SamuSwap.sol` is a fixed-rate buy/sell contract, not an AMM. Contract/build/CI/Resend work was present before this design was drafted; re-check the live Git state and preserve all pre-existing changes before editing shared files. No independent audit has been performed.

## Architecture

### Shared status and event boundaries

Each track owns its domain state and publishes a small, versioned status/event contract. The web/API may display read-only chain and market status, but it does not hold a wallet or execute transactions. A shared transactional outbox handles email only after the originating domain event is confirmed. An email failure may delay delivery but must never trigger or repeat an on-chain transaction.

Every chain/market value surfaced to a user includes its source, network/chain, block or observation time, and live/stale/unavailable state. Missing chain data remains unavailable; local fixtures and testnet values are never presented as mainnet data.

### Bittensor operations

Extend the existing adapter and operator tooling to report:

- subnet existence, activation state, and assigned `netuid`;
- current registration cost and the operator wallet’s available balance, when the configured read path can verify them;
- owner-configurable emission allocation and applicable on-chain parameter limits;
- miner/validator registration and metagraph state;
- last submitted weights and their finalized/read-back state, including commit/reveal pending status.

Provide operator commands for status, subnet registration/start, owner emission changes, and validator weight submission. Non-local operations require explicit network selection and explicit `netuid` where known; the CLI must not silently default to the root subnet. Dry-run/plan is the default. A write requires an explicit submit option and typed confirmation naming the network, action, and target. Immediately before execution, re-query chain identity, state, dynamic cost/limits, and balance; enforce configurable per-action spend caps and the SDK policy. Record intent, preflight result, transaction identifier, and finalized state. A submitted receipt alone is not success.

Remove implicit weight submission from a normal validator run. Evaluation-only behavior is the default; a weight write requires deliberate operator action. Wallet material remains outside the web/API and logs. Emission data is reported as protocol state, not as forecast or guaranteed income.

### Alpha and SAMU market readiness

**Bittensor Alpha:** query protocol-native Dynamic TAO subnet token/pool data. Do not deploy a substitute ERC-20 or infer an Alpha market before a subnet exists and its pool is observable. No automated trade or liquidity action is in this initial readiness track.

**SAMU EVM:** maintain separate chain-ID-scoped contract metadata and verify deployed source/address/ownership when supplied. The existing fixed-rate `SamuSwap` must not be described as a DEX price or market. Do not build a novel AMM. The current trading guide names Hotkeyswap V2 on chain 964 and provides router/factory/WTAO addresses, but says they came from documentation and have not been checked on-chain. Treat Hotkeyswap as an unverified candidate only; independently verify deployed code and router/factory/token relationships before any venue-specific integration. The initial release remains read-only. CEX work is limited to technically accurate listing-readiness evidence; exchanges independently decide whether to accept a listing.

Do not imply that SAMU represents company equity, subnet emissions, or a claim on revenue. A token listing is not a public-equity listing. No pool funding, trade execution, contract deployment, listing submission, valuation claim, or return promise is part of this implementation.

### Resend notifications

Replace simulated settings with authenticated, tenant-scoped persistence. A central event catalog covers account/access/security, credential lifecycle, billing/subscription, trace/report completion, and confirmed Bittensor/market operation outcomes. Mandatory security and billing notices cannot be disabled; optional product notices may have preferences.

Send a customer's message only to the affected account address. The platform owner receives configured, redacted operational summaries, not blind copies of private customer mail. Store event IDs and minimal delivery metadata in a durable outbox; deduplicate deliveries, retry with bounded backoff, expose failed/pending/delivered status, and never describe a dropped message as delivered. Never include API keys, wallet seeds, signing data, or other credentials in any email.

Configure `TRACEWARDEN_RESEND_API_KEY`, `TRACEWARDEN_EMAIL_FROM`, reply-to, and `TRACEWARDEN_OWNER_NOTIFY_EMAIL` through deployment settings. The sender must use a domain verified with Resend. The API key remains server-side and is entered through a secure secret-management path, never committed or sent in chat. Resend account creation, DNS verification, and plan quotas are external prerequisites; a free quota cannot be guaranteed by code.

## Security and production gates

- Keep testnet/local environments for reproducible testing. Production configuration explicitly selects the intended network and chain ID; RPC URLs, wallet paths, deployed addresses, and API keys are configuration, not embedded secrets. Network/chain IDs remain strict allowlist checks to fail closed.
- Review and test the existing Foundry build, unit tests, formatting, static analysis, and CI changes. Add cases for ownership controls, rate boundaries, accounting/solvency, slippage/deadline behavior, and deployment-chain mismatch as appropriate to the final contract design.
- Before any SAMU mainnet deployment or liquidity: obtain an independent audit of final source and deployment scripts, resolve/re-review findings, transfer privileged ownership to a properly configured multisig, publish a governance/rate/treasury policy, verify source and addresses, and complete legal review. Automated tests and static analysis are not an audit.
- Before any Bittensor mainnet write: an operator independently verifies the live network, current costs, funds, subnet/owner authority, emission limits, weight policy, and exact transaction payload. This design does not perform that write.
- Protect email and notification data with tenant isolation, event idempotency, bounded retention, and redaction. Secure credential reveal must not be replaced by email delivery.

## Verification and acceptance criteria

1. Bittensor tests prove no network write occurs without explicit submit and typed confirmation; wrong network/netuid, missing wallet, insufficient balance, stale state, spend-cap failure, SDK/chain error, rate limit, and commit/reveal pending states fail closed and are accurately reported.
2. Read models label network, block/time, and data provenance; a missing subnet or failed query never yields fabricated status, emission, price, or weight data.
3. Email tests prove preference persistence and tenant isolation, mandatory-event behavior, recipient routing, idempotency/retry, safe templates, and no credential material in messages. Resend tests use a fake transport; live sending requires user-managed provider configuration.
4. Contract/toolchain checks run locally/CI without private keys or broadcast; chain mismatch refuses deployment. Any actual production security audit is tracked separately and is not reported as completed by this work.
5. Documentation matches the implementation and distinguishes Gamma service payments from Alpha subnet markets, testnet evidence from mainnet evidence, and code readiness from listing/audit/production approval.
6. Existing user modifications remain intact; no changes to unrelated files, no live transaction, no mainnet deployment, and no liquidity funding occur during implementation.

## Open external inputs

- The repository documents Hotkeyswap V2 on chain 964 as a candidate, but its addresses have not been verified on-chain. The first market release remains readiness/read-only; confirm the venue and verify addresses before any later DEX integration.
- CEX targets and application requirements are external and may be specified later.
- A verified email sender domain and Resend credentials must be configured by the operator. Owner recipient configuration is deployment data, not a source-code constant.
- Independent contract audit, legal review, production wallet/multisig, mainnet subnet registration/funding, and release authorization remain outside this code design.

## Non-goals

- Guaranteeing token appreciation, subnet emissions, customer demand, revenue, or listing acceptance.
- Acting as a securities issuer, broker, exchange, custodian, or financial adviser.
- Building an AMM, bridge, automated market maker, or unsupervised trading/weight-setting bot.
- Taking custody of private keys or submitting live mainnet transactions as part of this session.
