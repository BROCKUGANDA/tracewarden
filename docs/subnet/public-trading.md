# How SAMU can become publicly traded

This page answers one question: **what would make SAMU tradeable by the
public, and what is missing today?** It replaces the old claim that SAMU
could be "listed on Gamma".

> Status: **nothing is registered or deployed on mainnet.** No subnet exists
> on finney, and the `SamuSwap` contract is not deployed to chain 964. This
> page is the plan, not a report of something done.

## 1. What Gamma is (and is not)

Gamma is a **service credit for one subnet**, worth one US dollar when it is
minted. A customer makes gamma by burning that subnet's alpha. A hotkey then
spends it at the subnet's service, and spent gamma is destroyed.

Gamma is **not** a market place. You cannot list a token there. Gamma cannot
be bought from or sold to another person as an investment. The only Gamma
things this repository does are:

- read a deposit and the credit a customer spent (`services/api`,
  `services/validator-runtime`);
- publish our service URL at a hotkey so customers can find the service.

So "get SAMU publicly traded on Gamma" is not a thing that can be done. The
rest of this page covers what *can* be done.

## 2. Two different tokens, do not mix them up

| | Bittensor subnet alpha | SAMU (this repo) |
| --- | --- | --- |
| Where it lives | Bittensor chain, per netuid | Subtensor EVM chain 964, an ERC20 |
| Who creates it | the chain, when the subnet is registered | the deploy script, once |
| Supply | capped at 21M per subnet, minted by emission | fixed 1,000,000,000 |
| How price is set | the subnet's TAO/alpha pool (an AMM) | your `samuPerTao` rate, or a DEX pool |
| Can it be swapped back | yes, in the subnet pool | yes, in `SamuSwap` while it holds TAO |

The chain makes its own alpha token. You cannot point a netuid at an
existing ERC20. So deploying SAMU does not give you a subnet token, and
registering a subnet does not give SAMU any price.

## 3. Path A: register the subnet (this is the real "public trading" path)

If you want a Bittensor token that the public can buy and sell at a market
price, the only way is a real subnet:

1. Fund the owner coldkey with the registration cost plus fees.
2. `btcli tx register-subnet -w tracewarden` and record the netuid.
3. `btcli tx start-call --netuid <N>` after the activation delay.
4. The subnet now has an alpha pool. Anyone can stake TAO into the subnet to
   buy alpha, and unstake to sell it. That is public trading, priced by the
   pool.
5. Set the identity (name, description, URL) so the subnet is findable.

Cost measured live on finney on 2026-12-13: **τ236.65**. The lock is not a
deposit; it becomes the subnet's starting TAO pool. The price decays over
about 100,800 blocks and doubles on each new registration, so check it again
right before you send. Full command sequence:
`docs/subnet/bittensor-setup.md`, section 11.

This path does **not** use the contracts in `contracts/evm`. The chain runs
the pool.

## 4. Path B: sell the SAMU ERC20 on a DEX on chain 964

The ERC20 in this repository can only trade where ERC20s trade: a DEX on
Subtensor EVM (chain 964). That needs three things:

1. The contract deployed and its source verified on the explorer.
2. A liquidity pool holding SAMU and TAO (as WTAO). `SamuSwap` is a
   fixed-rate swap, not a market: it needs TAO in the contract to pay
   sellers, and it pays only while that TAO lasts. A pool has no such limit;
   the price moves with each trade instead.
3. Someone who wants to buy it. A contract alone does not make a market.

The deploy workflow (`.github/workflows/deploy-mainnet.yml`) covers step 1.
`contracts/evm/script/AddLiquidity.s.sol` covers step 2.

### A DEX that runs on chain 964

**Hotkeyswap** is a Uniswap V2 style DEX on Subtensor EVM. It is the one we
have addresses for. These come from the Hotkeyswap docs; I did not call them
on chain, so check each one on the explorer before you send funds.

| Contract | Address | Source |
| --- | --- | --- |
| Router V2 | `0x067514bD489fa0E4cf3BF8eeCE4479362aeb2611` | docs.hotkeyswap.com |
| Factory V2 | `0xB98134710a655b05fb0D5F5AE8Fa4184915A42B0` | docs.hotkeyswap.com |
| WTAO | `0x272b921417197905b5a2736cadadbd842586ac6b` | docs.hotkeyswap.com |

There are also Uniswap V3 pool contracts verified on the chain explorer
(`evm.tao.app`, `bittensor.ai/explorer/evm`). This repository uses V2 because
the router call is simple; V3 needs a price range and a position token.

WATCH OUT: several different WTAO tokens exist on chain 964 with different
addresses. A pool must use the wrapped token that its router uses, or the
pair is wrong and nobody trades it.

### Step 2 in practice

```sh
cd contracts/evm
export TW_EXPECTED_CHAIN_ID=964
export TW_ROUTER=0x067514bD489fa0E4cf3BF8eeCE4479362aeb2611
export TW_FACTORY=0xB98134710a655b05fb0D5F5AE8Fa4184915A42B0
export TW_WTAO=0x272b921417197905b5a2736cadadbd842586ac6b
export TW_SAMU=<your deployed SamuraiToken>
export TW_LIQUIDITY_SAMU=1000000          # whole SAMU in the pool
export TW_LIQUIDITY_WTAO_WEI=1000000000000000000  # 1 TAO
forge script script/AddLiquidity.s.sol \
  --rpc-url "$BITTENSOR_EVM_RPC_URL" \
  --private-key "$DEPLOYER_PRIVATE_KEY" \
  --broadcast
```

The script stops unless the chain is the one you expect, the router, factory,
WTAO and SAMU all have code, the factory is the router's own factory, and you
hold both amounts. It wraps native TAO only when you ask it to.

How to choose the two amounts: the ratio sets the starting price. With
1,000,000 SAMU and 1 TAO, one whole SAMU starts at 0.000001 TAO. Any first
buyer moves that price a long way in a thin pool, so start small, or accept
that the price swings.

Risks that stay after the pool exists:

- Anyone can sell into your pool. The TAO you put in can be bought out.
- A thin pool is cheap to push around. Do not read its price as a valuation.
- Liquidity provider tokens are yours; if you remove liquidity, the market in
  SAMU stops.

## 5. What is still missing before either path

- [ ] Independent audit of `SamuraiToken.sol`, `SamuSwap.sol` and the deploy
      script. Unit tests are not an audit.
- [ ] Owner key moved to a multisig; deploy key retired. See
      "Getting a multisig on chain 964" in `contracts/evm/README.md`.
- [ ] Funding: τ236.65 or more for a subnet, or TAO for a swap and a pool.
- [ ] A written rate and treasury policy, published before anyone buys.
- [ ] Legal review. Selling a token for TAO can be a regulated offering in
      your jurisdiction. This page is not legal advice.

## 6. Plain summary

- You cannot list anything on Gamma, because Gamma is a credit, not a market.
- A Bittensor token becomes publicly traded when its subnet is registered
  and active; the chain then runs a pool that anyone can trade in.
- SAMU, the ERC20 in this repo, is a different asset. It can trade only if
  you deploy it, fund a pool, and find buyers.
- Neither path is complete today. Both need money, an audit, and your
  decisions, not more code.
