# Bittensor setup and testnet guide

How to stand up wallets, a miner and a validator for TRACEWARDEN on
Bittensor, and how to test everything you can test without a live chain.

> **Verification status.** This document marks every step as one of:
>
> - **verified locally** - run in this repository with the deterministic
>   `LocalChainClient` (no chain needed);
> - **verified on testnet** - `BittensorChainClient` read-only calls
>   (`metagraph`, `registration`, weight reads) were executed against the
>   Bittensor testnet with bittensor 11.3.8 (netuid 1, block 8.61M: 90
>   axon-announced miners, 129 validators). Windows cannot install the SDK
>   (no Windows wheels for `bittensor-core`; source builds are
>   execution-blocked), so run it in WSL/Linux: a ready-made environment
>   exists at `~/btenv` in WSL Ubuntu on this machine.
> - **requires live testnet + funded wallet** - weight submission and
>   registration; they refuse with `btcli` instructions until a wallet
>   exists. See section 3 and the faucet notes in the task register.
>
> Never run the testnet steps against mainnet with real funds until you have
> completed them on testnet first.

## 1. What TRACEWARDEN needs from the chain

The validator talks to the chain only through the `ChainClient` protocol in
`services/validator-runtime/src/tracewarden_validator/chain/client.py`:

| Method | Chain meaning |
| --- | --- |
| `metagraph(netuid)` | Registered miners (hotkey, uid, endpoint, stake) and validator hotkeys |
| `register(hotkey, netuid, endpoint_url)` | Register a miner and read back its uid |
| `registration(hotkey, netuid)` | Whether a hotkey is registered |
| `submit_weights(netuid, weights)` | Set hotkey → u16 weights |
| `last_weight_submission(netuid)` | Last submission (for the tempo interval) |
| `challenge_rotation(netuid)` | Current benchmark rotation id |

Two implementations exist:

- `LocalChainClient` (`chain/local.py`) - deterministic, in-memory, **verified
  locally**. It only returns what was explicitly registered with it.
- `BittensorChainClient` (`chain/bittensor_client.py`) - the real client over
  the documented bittensor v11 surface: reads via `subtensor.neurons.all` and
  `subtensor.weights.weights`; weight submission via the intent pipeline
  (`bt.intents.build('set_weights', ...)` → `sub.plan` → `sub.execute`)
  under a `bt.Policy` spend cap (`BT_MAX_SPEND_TAO`, default 1.0 TAO).
  **Reads and the plan-refusal path verified live on testnet**
  (bittensor 11.3.8). Writes need a loaded wallet and refuse with
  instructions when it is missing; the SDK imports lazily, so the module
  works everywhere and never fabricates chain data.

A full live testnet weight submission additionally needs a registered netuid
owned by a funded coldkey. Everything below that does not need chain state
is runnable today.

## 2. Install the Bittensor SDK v11

**requires live testnet** (not installed in this environment).

```bash
python -m venv .venv-bt
. .venv-bt/bin/activate            # Windows: .venv-bt\Scripts\activate
pip install "bittensor>=11,<12"
btcli --version
python -c "import bittensor; print(bittensor.__version__)"
```

Use a separate environment from the service venvs: the services do not
depend on `bittensor`, only the (future) chain adapter does.

## 3. Create wallets (coldkey / hotkey)

**requires live testnet.**

```bash
# Coldkey: holds TAO, controls registration. Create once, back it up.
btcli wallet new_coldkey --wallet.name tw-test

# Hotkey: the identity miners and validators register with.
btcli wallet new_hotkey --wallet.name tw-test --wallet.hotkey miner-1
btcli wallet new_hotkey --wallet.name tw-test --wallet.hotkey validator-1

btcli wallet list
```

Rules:

- One coldkey, separate hotkeys per role/machine.
- The miner hotkey you register on chain is the one you set as
  `TW_MINER_HOTKEY`; the miner runtime reports it on `/healthz` but does not
  read the chain itself.
- The validator hotkey is the key id validators sign requests with; miners
  hold a shared secret per validator hotkey in `TW_VALIDATOR_SECRETS` (see
  `docs/miner-integration-guide.md`). There is no `TW_VALIDATOR_HOTKEY`
  environment variable today: the CLI dispatches with the hotkey recorded in
  `miners.json`.
- Never commit mnemonics or key files; `.gitignore` excludes `.env*`.
  Note that `infrastructure/docker/docker-compose.yml` mounts
  `${TRACEWARDEN_WALLET_DIR:-~/.bittensor/wallets}` read-only into the miner
  containers even though the miner runtime does not use wallets; remove that
  mount in your deployment (tracked as R-6 in
  `docs/security/remediation-register.md`).

## 4. Get testnet TAO (funding)

**requires live testnet.** The legacy `btcli wallet faucet` command was removed
in the v11 CLI. Two funding paths work today:

1. The Miners' Union testnet faucet on Taoswap:
   <https://taoswap.org/testnet-faucet>.
2. A manual Discord request: join the Bittensor Discord
   (<https://discord.gg/bittensor>), post in the testnet-TAO request channel,
   and quote your coldkey ss58 address.

Always pass `--network test` to testnet `btcli` commands (`-n test` is the
same flag); without it they target mainnet. Verify arrival:

```bash
~/btenv/bin/btcli wallet balance --wallet tracewarden --network test
```

The TRACEWARDEN testnet wallet is already generated in WSL
(`~/.bittensor/wallets/tracewarden`, coldkey + `default` hotkey, sr25519):

- coldkey: `5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf`
- hotkey: `5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH`

Balance was verified on-chain at block 8,615,061 (τ1.0 free). Fund the
*coldkey*; registration and fees burn from it. τ1.0 is exactly the current
subnet-creation cost (`btcli subnets create-cost --network test`), so top up
before creating a subnet - fees and staking need headroom beyond the lock.
Testnet amounts are small but not free. Note the keys were created with
`--no-password` (unencrypted on disk) - acceptable for a throwaway testnet
wallet only.

Re-checked 2026-12-10 at block 8,626,988: free balance τ0.494 (some τ1.0
was spent on fees/transfers since), create-cost still τ1.000000000, so
creation is **blocked on funding** (shortfall ≈ τ0.51 plus fees). The
gated creation script refuses to submit until the balance covers cost +
fee margin: `scripts/subnet/create_testnet_subnet.sh` (check) and
`scripts/subnet/create_testnet_subnet.sh --create` (submit). After
creation, activate emission with `btcli hparams start` per the v11 guide
and record the netuid here.

## 5. Register on the subnet

**requires live testnet.** You need the netuid TRACEWARDEN uses on testnet.

```bash
# Discover the exact op catalog (JSON, agent-friendly) before mutating:
btcli tools --json

# Miner: register the hotkey (burn-based registration on most subnets).
# Preview with --dry-run first; it shows the fee and refuses nothing.
btcli subnets register --netuid <NETUID> --wallet tracewarden --wallet-hotkey default --dry-run
btcli subnets register --netuid <NETUID> --wallet tracewarden --wallet-hotkey default

# Validator hotkeys are registered the same way; stake makes them validators.
btcli stake add --amount 100 --wallet tracewarden --wallet-hotkey default --netuid <NETUID>
```

Flags: `--wallet` names the coldkey wallet, `--wallet-hotkey` the hotkey
within it; `--network test` (or `-n test`) overrides the configured network
for one call. Precedence: CLI flag > `BT_*` env var > `btcli config` file.

Check the metagraph:

```bash
btcli subnets metagraph --netuid <NETUID>
```

Registration cost is the economic sybil barrier (see
`docs/economics/incentive-mechanism.md`).

### 5.1 Devnet bring-up (verified live, 2026-02)

Before testnet funding arrived, the full pipeline was brought up on **devnet**
(`wss://dev.chain.opentensor.ai:443`, SDK network name `devnet`). Devnet has no
faucet either, but its standard Substrate dev URIs are pre-funded:
`//Alice` τ0.23, `//Bob` τ2.0, `//Charlie` τ6.99.

Verified sequence (all on-chain):

1. Fund the coldkey: `//Charlie` → tracewarden coldkey, τ2.0, tx `2045704-0006`.
   A plain object exposing `coldkey`/`coldkeypub`/`hotkey` = `Keypair.from_uri(uri)`
   satisfies the SDK's wallet protocol for signing.
2. Register the hotkey on netuid 3 (free slots, burn τ0.0005): UID 276,
   tx `2045821-0007`.
3. Stake τ0.5 to the hotkey on netuid 3: tx `2045825-0006`.

**Devnet quirk: `Token.BelowMinimum` on burned registration.** With devnet's
min burn of τ0.0005, the registration's TAO→alpha swap fee
(`fee = in × rate/(65535−rate)`, rate ≈ 33 ≈ 0.05%) is ~252 rao. In v11,
100% of swap fees go to the **raw Aura block-author account**
(`BlockAuthorFromAura` returns the authority key, unmapped). Devnet's five
Aura authority accounts are unfunded, and transferring a sub-ED amount (ED =
500 rao) to a non-existent account fails `Balances.BelowMinimum` — "The
receiving account would end up below the existential deposit". Diagnosis came
from the `ExtrinsicFailed` events of the shielded inner extrinsic plus the
subtensor source (`pallets/swap/src/pallet/swap_step.rs`,
`runtime/src/lib.rs BlockAuthorFromAura`). Fix: fund the authority accounts.
Their ss58 addresses are derivable from `Aura.Authorities` storage (32-byte
account, SS58 prefix 42); τ0.001 each suffices. After funding, registration
succeeds (tx `2045821-0007`). This does not affect testnet/mainnet, where the
burn (τ0.3+) produces fees above ED.

**Weight submission:** the subnet's `weights_rate_limit` (100 blocks on
netuid 3) gates the first `set_weights` from a freshly registered key; the
SDK preflight reports "Retry in ~N blocks" rather than submitting. No
validator permit is required to pass preflight on a started subnet.

**Verified submission (tx `2045927-0006`, block 2045929):** netuid 3 runs
commit-reveal (`commit_reveal_weights_enabled`), so the SDK's `set_weights`
commits a timelocked ciphertext (`SubtensorModule.TimelockedWeightsCommitted`)
and the **chain auto-reveals** it at `reveals_at` — after which
`SubtensorModule.Weights[3][276] = [(276, 65535)]` is publicly readable.
A rate-limited second `set_weights` during the commit window is refused
("last set N blocks ago") but nothing is lost: the pending commit reveals on
its own. `BittensorChainClient.last_weight_submission` reads the public row
back (it keys rows by the wallet's hotkey ss58 address, not the local hotkey
name). Live tests: `tests/test_chain.py::test_bittensor_live_devnet_*`.

## 6. Run a miner

**verified locally** (no chain):

```bash
cd services/miner-runtime
uv venv .venv && uv pip install -e ".[test]"

# The shared secret is per validator hotkey; hex-encode it (32 bytes shown).
TW_MINER_HOTKEY=miner-1 \
TW_VALIDATOR_SECRETS=validator-1=00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff \
TW_MINER_HOST=0.0.0.0 TW_MINER_PORT=9100 \
.venv/Scripts/python -m tracewarden_miner      # Linux/macOS: .venv/bin/python

curl -s http://127.0.0.1:9100/healthz
# {"status":"ok","miner_hotkey":"miner-1","analyzer":{"name":"rule-based","version":"1.0.0"}}
```

Optional: `TW_MINER_ANALYZER=strict` selects the high-precision analyzer.

The miner does **not** talk to the chain. It only needs to be reachable at the
endpoint URL recorded in its registration; advertising that endpoint on chain
is operator tooling (**requires live testnet**).

## 7. Run a validator

`C:/Users/HP/tmp` below is this machine's scratch directory; substitute your own path.

The validator's production loop is `ValidatorRuntime`
(`services/validator-runtime/src/tracewarden_validator/runtime.py`); the CLI
runs one local round. **verified locally**:

```bash
# 1. Produce a benchmark (benchmark-foundry).
cd services/benchmark-foundry
.venv/Scripts/python -m foundry generate --scenario prompt_injection --count 50 \
    --seed 42 --generated-at 1767225600 --out C:/Users/HP/tmp/twbench
wc -l C:/Users/HP/tmp/twbench/prompt_injection/1.0.0/validation.jsonl

# 2. Describe miners and start one (miner-runtime, section 6).
mkdir -p C:/Users/HP/tmp/twrun
cat > C:/Users/HP/tmp/twrun/miners.json <<'JSON'
[{"hotkey": "miner-1", "base_url": "http://127.0.0.1:9100",
  "secret_hex": "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff"}]
JSON

# 3. Run the validator CLI against one benchmark split.
cd services/validator-runtime
.venv/Scripts/python -m tracewarden_validator \
    --benchmark C:/Users/HP/tmp/twbench/prompt_injection/1.0.0/validation.jsonl \
    --miners C:/Users/HP/tmp/twrun/miners.json \
    --records C:/Users/HP/tmp/twrun/records
```

The miner from section 6 must be running. In this environment the 50-case
generation yields 10 validation cases; a run over them reports a mean per
miner and a recorded local weight submission:

```
miner-1: mean=0.3452 effective=0.3452 n=10 flags=-
weights submitted at block 3 (1 miners)
```

The weights line comes from `LocalChainClient` (`tx_hash` `local-00000003`): it
records a submission, it is not a chain transaction. Use
`--no-submit` to evaluate without submitting.

## 8. Submitting weights on chain

**requires live testnet** and an implemented `BittensorChainClient.submit_weights`.
The runtime already:

- normalizes scores to u16 weights summing to 65535
  (`tracewarden_core.weights.normalize_weights`),
- refuses to submit more often than
  `ValidatorConfig.min_weight_submission_interval_blocks` (default 100),
- persists a `WeightSubmissionRecord` with `scoring_version`,
  `benchmark_version`, block and tx hash.

On the real chain, weights take effect after the subnet tempo; verify
inclusion in a finalized block by reading back `last_weight_submission`
(metagraph weights) rather than trusting the extrinsic receipt alone.

## 9. Monitoring

- **Records**: `evaluations.jsonl` and `weight_submissions.jsonl` in the
  `--records` directory. Every row carries `scoring_version` and
  `benchmark_version`; `suspicion_flags` lists `fabricated_event_ref` /
  `duplicate_response_across_rotations`.
- **CLI stderr**: dispatch/evaluation failures are summarized by reason, and
  an empty aggregate exits non-zero - a silently empty result is never
  reported as success.
- **Grafana / Prometheus**: dashboards described in
  `docs/operations/README.md` cover validator weight submission and miner
  response rate once the services emit metrics in deployed environments.

## 10. Troubleshooting

| Symptom | Cause |
| --- | --- |
| `weight submission` skipped | Within `min_weight_submission_interval_blocks` of the last one |
| `no valid miner responses` | Every miner timed out, errored, or returned an invalid/incomplete response |
| Miner returns `401 nonce already used (replay)` | The same nonce was reused - generate a fresh nonce per request |
| Miner returns `401 timestamp outside allowed skew` | Clock drift over 60 s between validator and miner |
| `NotImplementedError: BittensorChainClient is an adapter seam` | Expected until the real adapter is implemented |

## 6. Gamma: the on-subnet service-payment rail

TRACEWARDEN's service hotkey can accept gamma (dollar-valued credits,
10^9 units per USD) from customers on the subnet. The adapter is
`tracewarden_validator.chain.GammaServiceClient`:

- Reads (free, unsigned, verified live on testnet): `deposit()` (deposit at a
  hotkey, or `None`), `spent_by()` (on-chain usage row — what a customer
  hotkey spent at our service; this reconciles usage metering),
  `service_listing()` (registered service URL, or `None`), `mint_quote()`.
- Write: `set_service(netuid, url)` lists TRACEWARDEN's service URL via the
  documented intent pipeline under the `bt.Policy` spend cap. It refuses with
  `btcli` instructions until the wallet exists, then with the SDK's preflight
  error until the hotkey is registered and funded — it never fakes a listing.

Current testnet state (verified at block ~8,613,750): no deposit at our
hotkey, no service registered on netuid 1, and **gamma minting disabled
network-wide or on the subnet** — the adapter surfaces that as
`GammaDisabled` instead of swallowing it. Funding and gamma enablement are
chain-side prerequisites; nothing in this repo can or should simulate them.

## 11. Mainnet launch runbook (2026-12-13, not yet executed)

State at audit time: **no Tracewarden subnet is registered anywhere.**
Code defaulted to netuid 1 (root) — now fail-closed (`--netuid` /
`TRACEWARDEN_NETUID` required for non-local networks). Registration cost
queried live on finney 2026-12-13: **τ237.02** (doubles per registration,
decays over 100,800 blocks ≈ 2 weeks; check again immediately before
sending: `btcli query subnet-registration-cost --json`). The lock is not a
deposit — it becomes the subnet's initial TAO pool reserve; owners recover
value only through emission (owner cut default 18%).

Owner wallet `tracewarden` (coldkey
`5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf`) held **τ0 free on
finney** at audit time — fund it with ≥ registration cost + fees + buffer
before step 2. Long-term, migrate ownership to a multisig with an Owner
proxy for operations (see Bittensor docs: Running a subnet → Secure the
owner account); a plain transfer does not move subnet ownership.

```bash
# 0. Fund the coldkey (finney) with >= cost + fees, then re-check price:
btcli query subnet-registration-cost --json
btcli wallet overview --wallet tracewarden

# 1. Dry-run, then register (signed by the coldkey):
btcli tx register-subnet --dry-run -w tracewarden
btcli tx register-subnet -w tracewarden   # capture assigned netuid from result

# 2. Activate after the chain activation delay:
btcli query subnet-start-schedule --netuid <N> --json
btcli tx start-call --netuid <N> -w tracewarden
btcli sudo get --netuid <N> --name subnet_is_active
btcli query subnet-emission-enabled --netuid <N>   # expect true for new subnets

# 3. Identity + hyperparameter tuning (owner-settable only):
btcli tx set-subnet-identity --netuid <N> -w tracewarden   # name/description/url/github
btcli query subnet-hyperparameters --netuid <N> --json
btcli tx set-hyperparameter --netuid <N> --name registration_allowed --value 1 -w tracewarden
# Defaults to consider: tempo 360, immunity_period 4096, max_allowed_uids 256,
# commit_reveal_weights_enabled true (default), weights_rate_limit is
# root-only (100) — the validator runtime also self-gates at 100 blocks.

# 4. Register miner + validator hotkeys (burn):
btcli subnets register --netuid <N> --wallet tracewarden --hotkey miner1 --max-burn <cap>

# 5. Serve endpoints. Axon info is an IP:port pair — miners/validators need
#    publicly reachable IP hosting (VPS via infrastructure/deployment/host),
#    not a *.onrender.com hostname.
btcli tx serve-axon --netuid <N> --wallet tracewarden --hotkey miner1 --ip <public-ip> --port <port>
```

Validator/miner runtimes then run with `TRACEWARDEN_NETWORK=finney
TRACEWARDEN_NETUID=<N>`. Emission split defaults: owner 18% / miners ~41% /
validators ~41% (owner-adjustable weekly via `btcli subnets emission`,
owner ≤33%, validator ≤50%, miner ≥33%). Do not mine on the owner hotkey —
miner emission to owner hotkeys is burned/recycled.

### Rehearsal attempt (2026-12-13, testnet)

- Unstaked the tracewarden wallet's α693 position (11,414.72 α693, uid 0,
  hotkey `default`) → free testnet balance τ1.144 (full-exit needed
  `--no-slippage-protection`; >5% price impact).
- Testnet registration cost queried live: **τ1.000000000**.
- `register-subnet --dry-run` OK (est. fee τ0.0017).
- Submit attempts (twice, minutes apart) rejected pre-inclusion with
  `RateLimitExceeded`: network registrations are rate-limited to one per
  7,200 blocks (~24h at 12s blocks) network-wide, plus per-key windows.
  Retry: `btcli tx register-subnet --network test -w tracewarden --yes`
  until the window opens, then `start-call` after the activation delay.

Mainnet funding: faucet TAO is testnet-only and cannot fund a mainnet
registration. Mainnet lock cost queried live 2026-12-13: **τ236.65**
(decays toward the floor over the 100,800-block lock-reduction interval,
doubles on each new registration). The tracewarden coldkey held τ0 free on
finney at audit time. Fund it by buying TAO on an exchange and withdrawing
over the Bittensor network to the coldkey SS58 address, by earning via
mining hotkeys already in the wallet, or via a crowdloan lease
(`register_leased_network`) where the community funds the lock and the
operator runs the subnet as beneficiary.

### Earn path: miner registration + axon publishing (rehearsed 2026-12-13)

Bittensor v11 has **no axon/dendrite networking stack**: miners keep their
own HTTP layer, publish `ip:port` on-chain with the ServeAxon intent, and
authenticate validator requests with hotkey-signed HTTP
(`bittensor.http_auth`). Tracewarden's miner implements both auth paths:
shared-secret HMAC (local/private pairs) and http_auth signature
verification (`TW_MINER_PUBLIC=1`, optional
`TW_MINER_ALLOWED_VALIDATORS` allowlist, `TW_MINER_EXPECTED_CRYPTO_TYPE`
scheme pin, default `1` = sr25519). The validator dispatcher can sign
http_auth requests when `TW_VALIDATOR_WALLET_NAME` is set.

Rehearsal on testnet (netuid 693, wallet `tracewarden`):

- `miner1` hotkey already registered (burn cost queried: τ0.0005).
- Miner served publicly (`TW_MINER_PUBLIC=1`) on 127.0.0.1:8091; a
  http_auth-signed challenge from the `default` hotkey returned
  **HTTP 200** with findings (replay: `services/miner-runtime/tests/test_http_auth.py`).
- `btcli tx serve-axon --netuid 693 --network test -w tracewarden
  --wallet-hotkey miner1 --ip <addr> --port 8091 --protocol 1` succeeded
  (extrinsic `8648272-0006`); loopback IPs are rejected by the chain,
  LAN/public IPs accepted. Production miners need publicly reachable
  hosting (VPS per `infrastructure/deployment/host`), not localhost.

Mainnet earning still requires funded registration: miner burn costs are
dynamic per subnet (`btcli subnets burn-cost <netuid>`; root currently
τ1.0 recycled, PoW registration available where the owner enables it via
`btcli subnets register --pow` at zero TAO cost), plus validator stake to
permit. The subnet lock itself (~τ236.65 at last query) remains the gate
for launching Tracewarden's own subnet — see the funding paths in §11.

### TAO smart contracts & transactions (added 2026-12-13)

Full inventory in `contracts/evm/README.md` (TAO contracts & transactions
section): 9 own contracts in `contracts/evm/src/` (WrappedTAO,
TaoStakingVault, TaoBridge, TaoSubnetOps, TaoSubscriptions, SamuVesting,
SamuAirdrop, SamuraiToken, SamuSwap-testnet-only), the vendored Uniswap V2
DEX stack, generated Solidity interfaces + vendored ABIs for **all 22**
Bittensor precompiles (`contracts/evm/abi/`, `src/precompiles/`), and one
env-driven transaction CLI (`contracts/evm/tao_ops.py`: transfer, wrap/
unwrap, bridge, stake/unstake/move/show, register-burn/subnet, set-weights,
crowdloan, swap, add/remove liquidity, subscriptions, airdrop, vesting).
Forge suite: 33/33 (`forge test` in `contracts/evm`, includes etched-mock
precompile tests).

Denomination rules (verified live on testnet 945): staking-v2 `addStake`
takes TAO rao with msg.value; `removeStake`/`moveStake`/`transferStake` and
`getStake` are **alpha-denominated** (1 alpha = 1e9 units). Live smoke:
wrap/unwrap, bridge-amount 0.001 TAO to the miner1 ss58 account, stake
0.01 TAO to netuid 693 (~865 alpha) then unstake back to 0, subscription
deposit — all status 1 (hashes in the contracts README). Swap/liquidity
paths are implemented and chain-guarded but await pool seeding (SAMU sits
in the samurai deployer account; needs its keystore password via
`contracts/evm/.samurai-pw`). Mainnet (964) sequence when funded: deploy
SAMU + DEX + these wrappers (`deploy_dex.py`, `deploy_tao_contracts.py` at
chain 964), seed SAMU/WTAO liquidity, then trade via `tao_ops.py swap`.

Platform wiring (2026-12-13): the contracts above are now surfaced in
Tracewarden itself — `GET /api/v1/tao/contracts|balances` and
`POST /api/v1/tao/tx-builder` (analyst + `tao:write`; unsigned payloads only,
wallets sign), plus Network → **TAO Contracts** in the web app (registry with
verified badges, live balances/stake, wrap/stake/bridge/subscribe actions).
Audit + bytecode verification + deployer-signed manifest:
`contracts/evm/AUDIT.md` / `SIGNED-MANIFEST.json` (5 wrappers verified by
bytecode hash; SAMU flagged unverified — unrecorded early build, probes pass).

Update (2026-12-13, later): SAMU redeployed from recorded Forge settings
(`0x1cF68b97…`, bytecode-verified ✅; legacy unrecorded-build token superseded),
Router02 patched to this factory's pair init-hash and redeployed, new
SAMU/WTAO pair seeded (10000 SAMU / 0.05 TAO) with a successful swap smoke —
DEX trading is live on testnet 945 and no longer needs the samurai password.
Blockscout explorer API remains unreachable from the build network; bytecode
attestation (`contracts/evm/AUDIT.md`) is the operative verification.

## Master-build drill (2026-12-16, WSL Ubuntu, bittensor 11.3.8)

Read/plan-only drill (no chain writes submitted this session):

- **Devnet metagraph read** (`tracewarden_validator --status --network devnet
  --netuid 3`, wallet `tracewarden/default`): status `ok` at block 2,101,195;
  hotkey `5GuRswcC…HHH` registered as UID 276 (stake read back); weight row
  still visible on chain: `Weights[3][276] = 65535` (row block 2,062,184).
  Metagraph currently shows 0 miners / 1 validator on devnet netuid 3, so a
  fresh loop+submit round has nobody to score — recorded, not forced.
- **ServeAxon plan** (`tracewarden_miner.serve_axon --network devnet
  --netuid 3 --ip 203.0.113.10 --port 9100`, plan-only): intent built and
  `sub.plan` accepted (exit 0, no extrinsic submitted). `--apply` was
  intentionally not executed: this session has no publicly reachable miner
  IP, and publishing a documentation-range IP would poison discovery.
- **Testnet creation gate** (`scripts/subnet/create_testnet_subnet.sh`,
  dry check): `create_cost_tao=1.000000000 free_tao=0.051` →
  `REFUSING: free tau0.051 < cost+fees tau1.050` (exit 2). Shortfall
  τ0.999; fund coldkey `5HVesp…gUf` via the Taoswap faucet before creation.

Drill classification: **PARTIAL** — devnet reads + ServeAxon plan verified
live; apply/loop-submit require a reachable miner IP and registered miners.

## Testnet loop on netuid 693 (2026-12-16, WSL)

Subnet 693 already exists (owner coldkey `5HVesp…gUf`, registered block
8,615,555) — creation is NOT repeated. Current metagraph: UID 0 validator
(`default` hotkey, permit, stake 5334.74 α) and miners `miner1/2/3`
(UIDs 1–3) advertising this workstation's WSL LAN IP
(`172.25.62.213:8091/9101/9102`) — reachable from the co-located validator,
not from external validators.

Full loop verified against testnet with miners served locally
(`TW_MINER_PUBLIC=1`, allowlist = validator UID 0 hotkey):

- Validator discovered all 3 miners via http_auth (no shared secrets).
- 21 challenges dispatched (7 foundry cases × 3 miners); all miners scored
  (mean composites ≈0.51–0.66 across runs; identical rule-based miners flag
  `duplicate_response_across_rotations`).
- **Weights submitted live**: `weights submitted at block 8671815 (3 miners)`
  (typed confirmation `SUBMIT WEIGHTS test 693`); readback shows visible
  weights with commit block 8671813.
- Bug found + fixed en route: public miners 401'd every signed challenge
  because `TW_MINER_HOTKEY_SS58` (http_auth receiver) was never set from
  `TW_MINER_HOTKEY` — `build_app_from_env` now derives it (commit 0b5bd8f,
  regression test included).

Remaining for external participation: miners must serve from a publicly
reachable IP (VPS + port 9100) and re-publish axons via
`scripts/subnet/serve_miner.sh --network test --netuid 693 --apply`;
coldkey free balance remains τ0.051 (faucet claim had not landed as of
2026-12-16), which still covers weight-submission fees but not new
registrations at scale.

## Public deployment on netuid 693 (2026-12-16, hetzner host 135.181.83.101)

Miners now serve publicly from the Hetzner host instead of the WARP'd
workstation (a WARP exit cannot be reached by external validators):

- Source at `/opt/tracewarden/src` (core + miner-runtime), venv
  `/opt/tracewarden/venv` with the `axon` extra (http_auth verification
  needs `bittensor.http_auth`; base install alone 401s every request).
- Three miners bound `0.0.0.0:8091/9101/9102`, `TW_MINER_PUBLIC=1`,
  allowlist = validator UID 0 hotkey; ufw opened for 8091-9102.
  Restart with `bash /opt/tracewarden/restart-miners.sh`.
- Axons re-published to `135.181.83.101`: txs `8672290-0006` (8091),
  `8672295-0006` (9101), `8672300-0006` (9102).
- Stake into 693: τ0.04, tx `8672334-0007` (MEV-shielded).
- Validator round against the public endpoints: all 3 miners scored
  (mean ≈0.554, n=7 each, `duplicate_response_across_rotations` flag as
  expected for identical rule-based miners) and **weights submitted at
  block 8,672,344**; readback `state: visible`
  (`5Hd…:21748, 5Gs…:21845, 5CP…:21942`, weight block 8,672,342).

**Funding re-check (later 2026-12-16):** all seven addresses from the
operator keys file checked on testnet — coldkey τ0.051, default hotkey
τ0.000, miner1 τ0.001, miner2/miner3 τ0.000, samu-owner/ops no balance
returned. No faucet credit had landed on any address. Deploy steps
requiring >τ0.051 (new subnet creation is moot — 693 exists; stake
top-ups, registration burns at scale) remain blocked until τ≥1.050 free
on coldkey `5HVesp…gUf`. The workstation's Cloudflare WARP public exit
is not externally reachable, which is why public serving moved to the
Hetzner host above (see "Public deployment on netuid 693"). Registration
burns at scale and subnet creation on a fresh netuid still need the
τ1.050 faucet credit; the deployed loop (serve-axon, stake, weights)
only needed the existing τ0.051.
