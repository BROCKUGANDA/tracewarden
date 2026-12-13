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

## Mainnet checklist

- [ ] Independent audit of `SamuraiToken.sol`, `SamuSwap.sol` and the deploy
      script; findings fixed and re-reviewed.
- [ ] Ownership moved to a multisig; deploy key retired.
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
