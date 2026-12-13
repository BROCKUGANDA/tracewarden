# SAMURAI contracts (Subtensor EVM)

Solidity sources for the SAMURAI token and the fixed-rate SAMU/TAO swap.
Build and test with Foundry; deploy to testnet (chain 945) or mainnet
(chain 964) with the same script and a different RPC.

> Status: **testnet only so far.** The code has unit tests but no independent
> audit. Do not put real TAO at risk before an audit. See "Mainnet checklist".

## Layout

```
SamuraiToken.sol        1,000,000,000 SAMU (18 decimals), fixed supply
SamuSwap.sol            buy/sell SAMU at a bounded owner-set rate, plus an
                        optional protocol fee (0% to 5%, off by default)
test/Samurai.t.sol      Foundry unit tests
script/Deploy.s.sol     chain-guarded deploy script (env driven)
script/AddLiquidity.s.sol  chain-guarded SAMU/WTAO pool on a V2 DEX
```

## Build and test

Install Foundry first with `foundryup` (https://getfoundry.sh). On Windows run
it from Git Bash and add `~/.foundry/bin` to `PATH`. Solidity files are checked
out with LF endings (see `.gitattributes`) so `forge fmt` gives the same result
on Windows and Linux.

```sh
cd contracts/evm
forge build
forge test -vv
forge fmt --check
```

CI runs the same commands (`.github/workflows/ci.yml`), plus a Slither pass.
There is no hard-coded RPC, chain ID, key or address in the sources: the
chain is selected by `--rpc-url` and checked against `TW_EXPECTED_CHAIN_ID`.

## Deploy

1. Copy `.env.example` to `.env` and fill it in. Do not commit it.
2. Pick the network:

   | Network | Chain ID | RPC (official, set it yourself)       |
   |---------|----------|---------------------------------------|
   | testnet | 945      | `https://test.chain.opentensor.ai`    |
   | mainnet | 964      | `https://lite.chain.opentensor.ai`    |

3. Export the values and run the script:

   ```sh
   export BITTENSOR_EVM_RPC_URL="..."
   export TW_EXPECTED_CHAIN_ID=945
   export TW_SAMU_PER_TAO=1000000000000000000000000
   export TW_PROTOCOL_FEE_BPS=100   # optional: 100 = 1%, 0 = off
   forge script script/Deploy.s.sol \
     --rpc-url "$BITTENSOR_EVM_RPC_URL" \
     --private-key "$DEPLOYER_PRIVATE_KEY" \
     --broadcast
   ```

   The script refuses to run when the RPC chain differs from
   `TW_EXPECTED_CHAIN_ID`. A wrong RPC cannot silently deploy to mainnet.

4. Record the two addresses in a manifest (the Python tools read
   `SWAP_MANIFEST`), then fund the swap:

   ```sh
   ~/twenv/bin/python fund_swap.py --amount 100000000
   ~/twenv/bin/python swap_smoke_test.py --buy-tao 0.001
   ```

5. Verify the sources on the network explorer so buyers can read the code.

### Deploy from GitHub Actions (mainnet, needs approval)

`.github/workflows/deploy-mainnet.yml` runs only when someone starts it by
hand. It cannot run on a push. Setup, once:

1. Add the repository secrets `TW_MAINNET_RPC_URL` and
   `TW_DEPLOYER_PRIVATE_KEY`.
2. Create an environment named `contracts-mainnet` and add required
   reviewers. This is the last human check before real TAO is spent.

The workflow then:

- stops unless the operator typed `MAINNET-964` and the inputs are sane
  (fee <= 500 bps, rate > 0);
- builds, tests and format-checks the contracts;
- stops if the RPC is not chain 964, or if the deployer has no TAO for gas;
- broadcasts, and keeps the broadcast record as a build artifact.

The deploy script still does its own chain check, so a wrong RPC cannot
deploy to the wrong network. No key, RPC or address lives in the sources.

## Ownership and control (read before mainnet)

- The deployer key owns the token supply and is the `SamuSwap` owner. That is
  a **single key that can reprice the swap and move the supply**. This is the
  central risk a reviewer will flag.
- Before mainnet, move ownership to a multisig (for example a Safe on chain
  964) with `transferOwnership` and `acceptOwnership`. Do not keep the owner
  role on a hot key.
- `setRate` allows at most a +/-50% change per call. That limits one
  transaction, not a sequence of them. Publish a rate policy.
- The owner can switch on a protocol fee with `setFeeBps` and set the address
  that collects it with `setFeeRecipient`. The fee is capped at 5% and is off
  by default. `withdrawFees` can only take native TAO above the seller
  reserve, the same limit as `withdrawProceeds`. Fees are counted in
  `accruedFees` and each one emits `FeeAccrued`, so the total is auditable on
  chain. Decide the fee before mainnet and publish it.
- Native accounting has two claims only, and they never overlap:
  - `sellerBacking()`: reserve that pays all sellers if every SAMU in
    inventory comes back at the current rate. It is gross of the fee, so
    setting the fee to 0 later cannot leave a seller unpaid.
  - `accruedFees`: fee not yet withdrawn. `feeWithdrawable()` is the part the
    balance can cover above the reserve.
  - `withdrawableExcess()`: owner proceeds above both. The fee is subtracted
    here, so `withdrawProceeds` and `withdrawFees` cannot take the same wei.
  - After any owner withdrawal, balance >= `sellerBacking()`. A test
    (`testSellerPaidAfterAllFeesWithdrawn`) withdraws every fee, then sells,
    and checks the seller is paid in full.
- `withdrawProceeds` can only take native TAO above the amount owed to
  sellers. Do not withdraw below that line.

## Getting a multisig on chain 964

The contract owner must be an address that exists on Subtensor EVM
(chain 964), so a multisig from another chain cannot be reused.

**Recommended: Safe (safe.global).** Safe is the standard EVM multisig
(2-of-3 or 3-of-5). Chain 964 is not one of Safe's officially supported
networks, so you deploy the Safe contracts (singleton, proxy factory,
compatibility fallback handler) to chain 964 yourself and verify them on the
explorer. The Safe tooling for this is documented at <https://docs.safe.global>
(see "Deploy Safe on a new chain" and `@safe-global/safe-deployments`). Then:

1. Add chain 964 to Safe{Wallet} as a custom network
   (`https://lite.chain.opentensor.ai`, currency TAO).
2. Create the Safe with the 2-of-3 signer set (ideally hardware wallets).
3. Fund the Safe with a little TAO for gas.
4. From the deployer key, run `script/TransferOwnership.s.sol` (see below).
5. From the Safe, execute `acceptOwnership()` on the token and the swap.

Other options if Safe is too heavy:

- A small OpenZeppelin-style multisig contract you deploy and verify
  yourself. More code to audit, but no external tooling.
- A single hardware-wallet owner (Ledger/Trezor). This is **not** a multisig:
  one lost or compromised key still controls the supply. Acceptable only as a
  short-lived interim step.

The TAO treasury itself (Substrate balances, not EVM contracts) is a separate
question: Substrate has a multisig pallet, and a multisig account is derived
from the signer set and threshold (polkadot.js apps can create and sign).
`btcli` does not expose it. The EVM Safe and the Substrate multisig are
different addresses; decide which one holds what.

**Can you ignore it?** You can, but then one hot key can reprice the swap and
move the entire token supply. With real TAO in the swap that is the central
risk of the deployment. If you must defer, at least move the owner to a
hardware wallet before mainnet and publish the key-management policy.

### Transferring ownership

`script/TransferOwnership.s.sol` nominates the multisig as the new owner of
both the token and the swap (the two-step pattern needs the nominee to
accept). It reads everything from the environment, checks the chain ID, and
by default refuses a new owner that is not a contract:

```sh
export BITTENSOR_EVM_RPC_URL="https://lite.chain.opentensor.ai"
export TW_EXPECTED_CHAIN_ID=964
export TW_SAMU_TOKEN=0x...
export TW_SAMU_SWAP=0x...
export TW_MULTISIG=0x...   # the Safe proxy address
forge script script/TransferOwnership.s.sol \
  --rpc-url "$BITTENSOR_EVM_RPC_URL" \
  --private-key "$DEPLOYER_PRIVATE_KEY" \
  --broadcast
```

After that, the multisig owns nothing yet: each contract has
`pendingOwner = TW_MULTISIG`. Execute `acceptOwnership()` on both contracts
from the Safe, then verify `owner()` on chain. Retire the deployer key.

## Mainnet checklist

- [ ] Independent audit of `SamuraiToken.sol`, `SamuSwap.sol` and the deploy
      script; findings fixed and re-reviewed.
- [ ] Ownership nominated with `script/TransferOwnership.s.sol` and accepted
      by the multisig; `owner()` verified on chain; deploy key retired.
- [ ] Rate and treasury policy written down and published.
- [ ] Monitoring on `RateUpdated`, `ProceedsWithdrawn`, `FeeUpdated`,
      `FeeAccrued`, `FeesWithdrawn` and swap balances; alert when
      `balance < sellerBacking() + accruedFees` or when
      `withdrawableExcess()` falls below the fee ledger.
- [ ] Addresses published with the audit report before any liquidity.
- [ ] Legal review of the token: a sale of a token for TAO may be a regulated
      offering in your jurisdiction. This repository is not legal advice.

## About "listed on Gamma"

Gamma is **not** a market, and nothing is listed on it. Gamma is a
Bittensor service credit: a subnet's customer burns that subnet's alpha to
mint dollar-valued credit, and spends it at the subnet's service. Gamma
cannot be sold, so no token can "list on Gamma".

What the API and the validator do with Gamma is read deposits and spent
credit, and publish our service URL at a hotkey. That is metering, not
listing.

For public trading, see `docs/subnet/public-trading.md`. In short: a
Bittensor subnet's own token (alpha) trades in that subnet's pool once the
subnet is registered on chain. The SAMU ERC20 here is a separate asset on
the Subtensor EVM chain and is never the subnet alpha.

## DEX stack (WTAO + Uniswap V2) — testnet rehearsal

Vendored Uniswap V2 sources under `lib/` (v2-core + v2-periphery + uniswap-lib;
GPL-3.0 upstream — keep license notices when redistributing).

Build artifacts into `out-dex/` (gitignored):

```bash
# core (solc 0.5.16)
solc-v0.5.16 --bin --abi --optimize -o out-dex \
  lib/@uniswap/v2-core/contracts/UniswapV2Factory.sol \
  lib/@uniswap/v2-core/contracts/UniswapV2Pair.sol
# periphery (solc 0.6.6)
solc-v0.6.6 --bin --abi --optimize -o out-dex --allow-paths <abs path to lib> \
  "@uniswap/v2-core/=lib/@uniswap/v2-core/" "@uniswap/lib/=lib/@uniswap/lib/" \
  lib/v2-periphery/contracts/test/WETH9.sol \
  lib/v2-periphery/contracts/UniswapV2Router02.sol
```

Deploy + optional liquidity seed (env-driven, refuses on chain mismatch):

```bash
BITTENSOR_EVM_RPC_URL=... BITTENSOR_EVM_CHAIN_ID=945 \
SWAP_DEPLOYER_KEYSTORE=... SWAP_PASSWORD_FILE=... \
SWAP_SAMU_ADDRESS=0x... TW_SKIP_LIQUIDITY=1 \
uv run --with web3 python deploy_dex.py
```

Testnet (945) deployment recovered in `dex-manifest.json` (pool not yet seeded).

## TAO contracts & transactions (complete set)

Own contracts live in `src/` (solc 0.8.24, Foundry: `forge test`, 33 tests).
Vendored Uniswap V2 sources stay under `lib/` (build via `out-dex/` flow
above). Precompile ABIs for **all 22** Bittensor precompiles are vendored in
`abi/*.json` (from the installed SDK); Solidity interfaces are generated —
never hand-edit — by `python3 gen_precompile_interfaces.py` into
`src/precompiles/PrecompileInterfaces.sol` (includes `PrecompileAddresses`).

### Contracts

| Contract | Purpose | Testnet 945 |
|---|---|---|
| `src/WrappedTAO.sol` | WETH9-style native TAO wrapper (DEX pair asset) | `0x704E357E1D7Ee5f26a8BD3c2fDedA8A50102139B` |
| `src/TaoStakingVault.sol` | staking-v2 wrapper: stake (TAO rao) / unstake+move+transfer (alpha) | `0x7A994699fd4b772921996841b5e618c879F5DC2d` |
| `src/TaoBridge.sol` | balance-transfer wrapper EVM<->ss58 (owner dispatch) | `0x341C512a79EDf33D17fE27bD80aaAC7d4b838892` |
| `src/TaoSubnetOps.sol` | subnet registration, burned register, weights, crowdloans | `0x03F39Db793944b07F664eD85e8f45Fdac9c54c4E` |
| `src/TaoSubscriptions.sol` | recurring native-TAO subscriptions (escrow + merchant pull) | `0x837995d63fF77B7f7DF5818Ef7d2791987435B01` |
| `src/SamuVesting.sol` | linear+cliff ERC20 vesting (SAMU allocations) | source only (deploy via env, below) |
| `src/SamuAirdrop.sol` | Merkle-proof SAMU claims + post-deadline sweep | source only (deploy via env, below) |
| `src/SamuraiToken.sol` | SAMU ERC20 (1B supply) | `0x1cF68b97Ec6b85a8BBB5623098642D18Da369369` (recorded-settings redeploy 2026-12-13; legacy `0x4a9b3ac30ce2d7da963010cdb6a2d55e58d14bf7` superseded) |
| `src/SamuSwap.sol` | fixed-rate SAMU<->TAO swap — **testnet only, never mainnet** | see swap manifest |
| DEX stack (WrappedTAO is the pair asset on new deploys) | Uniswap V2 Factory/Router02/pair | `dex-manifest.json` |

Deploy: `forge build`, then `deploy_tao_contracts.py` (env-driven, chain-guarded;
optional `TW_AIRDROP_ROOT`/`TW_VESTING_BENEFICIARY` deploys). Writes
`tao-contracts-manifest.json`. Mainnet (964): same script with 964 RPC —
SAMU and the DEX stack must be deployed/seeded there first (see
`docs/subnet/bittensor-setup.md` §11 funding paths).

### Denominations (verified live on 945)

- EVM native value: wei (1 TAO = 1e18). Substrate amounts: rao (1 TAO = 1e9).
- staking-v2 `addStake(hotkey, amountRao, netuid)` is payable: send
  `amountRao * 1e9` wei. `removeStake`/`moveStake`/`transferStake` amounts are
  **alpha-denominated** (1 alpha = 1e9 units) — `getStake` returns alpha
  units. (Live: 0.01 TAO bought ~865.4 alpha on testnet 693; rao-denominated
  unstake reverts `AmountTooLow`; min stake for add is above 0.001 TAO.)

### Precompiles (all 22; address = index zero-padded to 40 hex)

| Name | Index | Address | Use |
|---|---|---|---|
| balance-transfer | 2048 | `0x0000000000000000000000000000000000000800` | EVM mirror -> ss58 transfers |
| staking (v1, deprecated) | 2049 | `0x0000000000000000000000000000000000000801` | legacy staking (avoid) |
| metagraph | 2050 | `0x0000000000000000000000000000000000000802` | read neuron/subnet state |
| subnet | 2051 | `0x0000000000000000000000000000000000000803` | register network, hyperparameters |
| neuron | 2052 | `0x0000000000000000000000000000000000000804` | burned/PoW register, weights, serving |
| staking-v2 | 2053 | `0x0000000000000000000000000000000000000805` | add/remove/move/transfer stake |
| uid-lookup | 2054 | `0x0000000000000000000000000000000000000806` | EVM address -> uid(s) |
| alpha | 2056 | `0x0000000000000000000000000000000000000808` | alpha pool prices/sim swaps (read) |
| crowdloan | 2057 | `0x0000000000000000000000000000000000000809` | crowd-funded registration locks |
| leasing | 2058 | `0x000000000000000000000000000000000000080a` | subnet leasing |
| proxy | 2059 | `0x000000000000000000000000000000000000080b` | proxy delegations |
| address-mapping | 2060 | `0x000000000000000000000000000000000000080c` | EVM -> ss58 mirror account id |
| voting-power | 2061 | `0x000000000000000000000000000000000000080d` | validator stake EMA reads |
| balance | 2062 | `0x000000000000000000000000000000000000080e` | free balance / total issuance |
| scheduler | 2063 | `0x000000000000000000000000000000000000080f` | scheduled call metadata (read) |
| drand | 2064 | `0x0000000000000000000000000000000000000810` | randomness beacon reads |
| timestamp | 2065 | `0x0000000000000000000000000000000000000811` | runtime timestamp reads |
| runtime-configuration | 2066 | `0x0000000000000000000000000000000000000812` | global config reads |
| precompile-registry | 2067 | `0x0000000000000000000000000000000000000813` | precompile lifecycle reads |
| gamma | 2068 | `0x0000000000000000000000000000000000000814` | gamma mint/hold/move/spend |
| ed25519-verify | 1026 | `0x0000000000000000000000000000000000000402` | prove ss58 key ownership |
| sr25519-verify | 1027 | `0x0000000000000000000000000000000000000403` | prove sr25519 ownership |

### Transactions (`tao_ops.py`)

One env-driven CLI covers every path: `transfer`, `wrap`, `unwrap`,
`bridge-all`, `bridge-amount`, `stake`/`unstake`/`move-stake`/`show-stake`
(direct precompile or `--via-vault`), `register-burn`, `register-subnet`,
`set-weights`, `crowdloan`, `swap`, `add-liquidity`, `remove-liquidity`,
`sub-deposit`/`sub-claim`/`sub-cancel`, `airdrop-claim`, `vesting-release`.
Hotkeys accept `--hotkey-ss58` or `--hotkey-hex`.

Testnet 945 smoke (2026-12-13, all status 1): wrap 0.01 + unwrap 0.005 TAO;
bridge-amount 0.001 TAO EVM->miner1 ss58 (`fc7e0fb2...`); stake 0.01 TAO ->
netuid 693 miner1 (`37b18508...`, ~865 alpha), unstake 865 alpha
(`4eb63423...`, back to 0); TaoSubscriptions subscribe 0.02 TAO (`4045da95...`).
Swap/add-liquidity commands are ready but need pool seeding first (SAMU
transfer from the samurai deployer account).

Audit, bytecode verification & signing: see `AUDIT.md` (Slither dispositions,
bytecode-hash attestation in `verification-report.json`, deployer signature in
`SIGNED-MANIFEST.json`). Reproduce with `verify_contracts.py`, then
`gen_api_registry.py` to refresh the API registry's verified flags. Platform
surface: `GET /api/v1/tao/contracts`, `GET /api/v1/tao/balances`,
`POST /api/v1/tao/tx-builder` (services/api) and Network → TAO Contracts in
the web app (wallet-signed actions; API never holds keys).
