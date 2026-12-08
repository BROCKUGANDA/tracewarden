# Changelog

## v0.2.0 (2026-12-08)

- Validator metagraph: validators (neurons holding a permit) are no longer
  emitted as miner dispatch targets; neurons without an axon are skipped.
- Validator CLI: `--network` / `TRACEWARDEN_NETWORK` and `--netuid` /
  `TRACEWARDEN_NETUID` choose between the in-process local chain and a real
  Bittensor network, and a warning lists metagraph miners with no dispatch
  secret instead of silently reaching no one.
- Validator CLI covered end to end by `tests/test_cli.py` (local round,
  network wiring against a fake metagraph, no-reachable-miner exit, and a
  loud failure when the chain is unreachable).
- Dependency and compatibility matrix (`docs/architecture/dependency-matrix.md`).
- Acceptance criteria sections for the API, `tracewarden-core` and
  `tracewarden-sdk`; every service README now states its verified checks.
