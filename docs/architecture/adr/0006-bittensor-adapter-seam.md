# 0006: Bittensor adapter seam

- Status: Accepted
- Date: 2026-12-08

## Context

The subnet talks to the Bittensor chain: it reads the metagraph, dispatches
challenges to miners over the axon protocol, and sets weights. The chain is
an external system we do not control, it is unavailable in tests and CI, and
its APIs change between releases.

## Options

1. **Call the chain directly from business logic** - fastest initially, but
   untestable and couples scoring to network state.
2. **Adapter interface with a deterministic local implementation** - business
   logic depends on a narrow protocol; the real chain-backed adapter is one
   implementation, a local in-memory one is another.

## Decision

We depend on a narrow adapter seam: metagraph reads, weight submission and
miner dispatch go through an interface. A deterministic local implementation
(in-memory metagraph, recorded weights) backs tests and offline development.
The chain-backed implementation is wired only in deployed environments.

We never fabricate chain data. Where the real chain is unavailable, code uses
the local adapter explicitly and says so, rather than inventing emissions or
miner results.

## Consequences

- Scoring and weight normalization are unit-testable without a chain.
- Swapping Bittensor SDK versions is localized to the adapter.
- Deployments must select the real adapter via configuration; the default in
  tests is the local one.
- Features that only the chain can provide (emissions, registration cost)
  cannot be exercised in CI and are covered by integration environments.
