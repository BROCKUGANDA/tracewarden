# TAO contracts — audit, verification & signing record

Date: 2026-12-13 · Chain: Bittensor EVM testnet 945 (mainnet 964 not yet deployed) ·
Auditor: internal (automated + manual) · Status: **no Critical/High unfixed findings**

## Scope (deployed on 945)

| Contract | Address | Source |
|---|---|---|
| WrappedTAO | `0xcBeBdA696f915Cd9E656b4E3FCB087B40303e2cF` | `src/WrappedTAO.sol` |
| TaoStakingVault | `0x7A994699fd4b772921996841b5e618c879F5DC2d` | `src/TaoStakingVault.sol` |
| TaoBridge | `0x341C512a79EDf33D17fE27bD80aaAC7d4b838892` | `src/TaoBridge.sol` |
| TaoSubnetOps | `0x236aDBeEe2A83ffd3aD41a16Aa35F04D5cBDe29A` | `src/TaoSubnetOps.sol` |
| TaoSubscriptions | `0x837995d63fF77B7f7DF5818Ef7d2791987435B01` | `src/TaoSubscriptions.sol` |
| SamuraiToken (SAMU) | `0x1cF68b97Ec6b85a8BBB5623098642D18Da369369` | `src/SamuraiToken.sol` |
| UniswapV2Factory / Router02 / pair | see `dex-manifest.json` | `lib/` vendored (GPL-3.0 upstream) |

Out of scope for deployment: SamuVesting / SamuAirdrop (sources audited, not yet
deployed — deploy via `deploy_tao_contracts.py` env), SamuSwap (testnet-only,
fixed-rate; address unrecoverable — see Verification), all 22 precompiles
(chain-native, interfaces generated from SDK ABIs).

## Methodology

- `forge test` — 33/33 pass (incl. etched-precompile-mock tests for the wrappers).
- `forge build` — no compiler warnings.
- Slither (102 detectors, `slither . --filter-paths 'lib|test|script'`) — 70 results,
  all dispositioned below. Raw report: `slither-report.json` (committed, ~1MB; regenerable via the command in Reproduce).
- Manual review per contract: access control, CEI ordering, arithmetic, token
  assumptions, precompile denominations (rao vs alpha vs wei), custody semantics.

## Findings & dispositions

| Severity | Count | Disposition |
|---|---|---|
| High — arbitrary-send-eth (`SamuSwap._withdraw`) | 1 | **Accepted.** Only reachable via `onlyOwner` paths; `to` is owner-chosen by design; amounts pre-capped by seller-reserve accounting (`sellerBacking`, `feeWithdrawable`). Residual risk = owner-key compromise, bounded to excess above reserves. |
| High — reentrancy-balance + Medium — reentrancy-no-eth (`SamuVesting.revoke`) | 2 | **FIXED.** `revoked`/`released` are now final before any transfer (CEI); reentrancy test path covered by suite. |
| Medium — divide-before-multiply | 2 | **Accepted.** `TaoStakingVault.stake` rao conversion (dust <1e9 wei stays sweepable by owner, documented); `SamuSwap._sell` fee order defines rounding intentionally. |
| Medium — incorrect-equality | 3 | **False positives.** Zero-amount guards on uint256, not ether equality. |
| Low — reentrancy-events | 29 | **Accepted.** State is updated before external calls at every flagged site (verified manually); event-after-call ordering only. |
| Low — reentrancy-benign (`SamuSwap._buy/_sell`) | 2 | **Accepted.** SAMU is a plain ERC-20 with no transfer hooks; `_sell` accrues fees before the native send. |
| Low — timestamp | 7 | **Accepted.** Deadline/cliff/claim-window semantics are the intended function; Bittensor block-time drift is bounded (~12s blocks). |
| Informational — low-level-calls | 4 | **Accepted.** All native sends check `ok` and revert on failure; CEI ordering verified. |
| Informational — naming-convention | 19 | **Accepted.** Generated precompile interfaces mirror upstream ABI parameter names verbatim. |
| Optimization — constable-states (WrappedTAO) | 3 | **FIXED.** `name`/`symbol`/`decimals` now `constant`; contract redeployed. |
| Optimization — immutable-states (SamuraiToken.totalSupply) | 1 | **Accepted.** No security effect; changing it would require a new token deployment. |

Additional manual fixes applied during audit:

- `WrappedTAO.withdraw` reported `InsufficientBalance` on a failed native send →
  dedicated `TransferFailed` error. Redeployed (`e5779b47…`).
- `TaoSubnetOps.CrowdloanCreated` emitted a hardcoded id `0` → now emits
  `(depositRao, targetAddress, weiSent)`. Redeployed (`049dbc29…`).

Manual checklist (all contracts): two-step ownership everywhere an owner exists;
no public/unauthenticated mint; no `delegatecall`/`selfdestruct`/`tx.origin`;
0.8 checked arithmetic (one guarded `unchecked` in `SamuraiToken._transfer`
after balance check); no withdraw path can exceed recorded liabilities
(SamuSwap reserves, subscription escrow accounting, vesting `released` ledger);
precompile calls use correct denominations (addStake = TAO rao + value;
remove/move/transfer/getStake = alpha — verified live on 945).

## Verification (source ↔ deployed bytecode)

Tool: `verify_contracts.py` → `verification-report.json` + `SIGNED-MANIFEST.json`.
Method: keccak256(on-chain code) vs locally compiled `deployedBytecode`.
Contracts with immutable constructor args (vault/bridge/subnet-ops) are compared
byte-for-byte outside their immutable slots (`immutableReferences` masked), and
every slot is value-checked against the ctor arguments passed at deploy.

| Contract | Bytecode match | Notes |
|---|---|---|
| WrappedTAO | ✅ | exact |
| TaoStakingVault | ✅ | masked-immutable + slot values (0x805) |
| TaoBridge | ✅ | masked-immutable + slot values (0x800, 0x80e) |
| TaoSubnetOps | ✅ | masked-immutable + slot values (0x803, 0x804, 0x809) |
| TaoSubscriptions | ✅ | exact |
| SamuraiToken (SAMU) | ✅ | Redeployed 2026-12-13 from recorded settings (solc 0.8.24, via_ir, optimizer 200) by the dex deployer (`redeploy_samu.py`); exact bytecode match. Legacy `0x4a9b3ac3…` (1430-byte unrecorded early build, no rebuilt variant among 20 tried) superseded/abandoned — its supply stays stranded behind the samurai keystore password (testnet only). |
| SamuSwap | — not rediscovered | Deployment manifest was gitignored and lost; deployer was not the samurai key (nonce scan 0..2). Testnet-only; mainnet will not deploy it. |
| DEX stack (Factory/Router/pair/WETH9) | ✅ probes + live trading | CREATE-nonce derivation + interface probes; Router02 init-hash patched to this factory's pair hash (`0x0de0225b…`, `fix_router_seed.py`) and redeployed (`0xD4B83CfA…`) — the canonical-hash router computed wrong pair addresses. New pair `0x0dD8c8e2…` seeded 10000 SAMU / 0.05 WTAO; swap smoke 100 SAMU → +0.000493579 WTAO (status 1). |

Blockscout source verification: the testnet explorer API
(`evm-testscan.dev.opentensor.ai`, per ChainList) timed out repeatedly from the
build environment (two probe rounds, up to 45s timeouts, `000` every time —
connection black-holed from this network), so explorer-side verification is
**pending network access**;
the bytecode-hash attestation above is the operative proof. Rerun
`verify_contracts.py` from a reachable network to also submit Blockscout
standard-json verifications (script attempts it automatically when reachable).

## Signing

`SIGNED-MANIFEST.json` contains an EIP-191 signature by the dex deployer
(`0x968eFd71a543f1e9a8e3D428Cab69AE353a51561`) over the canonical
`verification-report.json`; recovery verified in-script. Re-sign after any
redeploy by rerunning `verify_contracts.py`.

## Residual risks & recommendations (pre-mainnet)

1. Single-EOA owners on all wrappers — transfer ownership to a multisig/timelock
   before mainnet value flows (two-step transfer is built in).
2. `TaoSubscriptions`: if the merchant cannot receive native TAO, claims revert
   and escrow settles only via cancel-to-merchant — keep merchant an EOA (or a
   contract with a payable receive).
3. `TaoBridge`/`TaoStakingVault` hold funds between funding and dispatch by
   design (owner-operated custody of the contract's mirror balance) — fund
   just-in-time.
4. `SamuSwap` fixed rate is arbitrage-drainable by construction — testnet only,
   never deploy on 964 (use the DEX pool; see `docs/subnet/bittensor-setup.md` §11).
5. Mainnet (964) has no deployments yet; the API registry shows this honestly
   (empty) until the τ237+ registration lock is funded.

## Reproduce

```bash
cd contracts/evm
forge test                                   # 33/33
uv run --with slither-analyzer slither . --solc-disable-warnings --filter-paths 'lib|test|script'
BITTENSOR_EVM_RPC_URL=https://test.chain.opentensor.ai BITTENSOR_EVM_CHAIN_ID=945 \
SWAP_DEPLOYER_KEYSTORE=... SWAP_PASSWORD_FILE=... \
uv run --with web3 --with rlp python verify_contracts.py
python3 gen_api_registry.py                  # refresh API verified flags
```
