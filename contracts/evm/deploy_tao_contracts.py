#!/usr/bin/env python3
"""Deploy the TAO wrapper contracts on Bittensor EVM (945 testnet, 964 mainnet).

Contracts: WrappedTAO, TaoStakingVault (staking-v2 0x805), TaoBridge
(balance-transfer 0x800 + balance 0x80e), TaoSubnetOps (subnet 0x803,
neuron 0x804, crowdloan 0x809), TaoSubscriptions (merchant = deployer,
0.01 TAO / 86400s defaults, env-overridable). Optional: SamuAirdrop when
TW_AIRDROP_ROOT is set, SamuVesting when TW_VESTING_BENEFICIARY is set.

Artifacts: Forge output under out/<Name>.sol/<Name>.json (run `forge build`
first). Writes tao-contracts-manifest.json.

Env (required, no hard-coded chain/key defaults):
  BITTENSOR_EVM_RPC_URL, BITTENSOR_EVM_CHAIN_ID,
  SWAP_DEPLOYER_KEYSTORE, SWAP_DEPLOYER_PASSWORD or SWAP_PASSWORD_FILE
Optional: TW_SAMU_ADDRESS (vesting/airdrop token; required for those),
  TW_SUB_PRICE_WEI, TW_SUB_PERIOD_SECONDS,
  TW_AIRDROP_ROOT (0x hex), TW_AIRDROP_DEADLINE (unix ts),
  TW_VESTING_BENEFICIARY, TW_VESTING_START, TW_VESTING_CLIFF_SECONDS,
  TW_VESTING_DURATION_SECONDS, TW_VESTING_REVOCABLE (0/1)
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from web3 import Web3
from web3 import Account


def _with_retry(fn, attempts: int = 6, delay: float = 8.0):
    """Retry an RPC call on 429/connection errors with linear backoff."""
    last_exc = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 — re-raised after budget
            last_exc = exc
            msg = str(exc)
            if "429" in msg or "Too Many Requests" in msg or "Connection" in msg or "Timeout" in msg:
                wait = delay * (i + 1)
                print(f"RPC throttled ({type(exc).__name__}); retrying in {wait:.0f}s")
                time.sleep(wait)
                continue
            raise
    raise last_exc  # type: ignore[misc]


def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"{name} is required (no hard-coded defaults)")
    return value


RPC = _require_env("BITTENSOR_EVM_RPC_URL")
EXPECTED_CHAIN_ID = int(_require_env("BITTENSOR_EVM_CHAIN_ID"))
KEYSTORE_PATH = _require_env("SWAP_DEPLOYER_KEYSTORE")
HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "out"

# Precompile addresses (index zero-padded; see src/precompiles/PrecompileInterfaces.sol)
def _pre(index: int) -> str:
    return Web3.to_checksum_address("0x%040x" % index)

PRE_BALANCE_TRANSFER = _pre(2048)
PRE_BALANCE = _pre(2062)
PRE_SUBNET = _pre(2051)
PRE_NEURON = _pre(2052)
PRE_STAKING_V2 = _pre(2053)
PRE_CROWDLOAN = _pre(2057)


def _assert_chain(w3: Web3) -> None:
    actual = w3.eth.chain_id
    if actual != EXPECTED_CHAIN_ID:
        raise SystemExit(
            f"chain mismatch: RPC reports chain {actual}, expected {EXPECTED_CHAIN_ID} — refusing to run"
        )


def _load_account(w3: Web3):
    keyfile = json.loads(Path(KEYSTORE_PATH).read_text())
    expected = Web3.to_checksum_address(keyfile["address"])
    candidates: list[str] = []
    env_pw = os.environ.get("SWAP_DEPLOYER_PASSWORD", "")
    if env_pw:
        candidates.append(env_pw)
    pw_file = os.environ.get("SWAP_PASSWORD_FILE", "")
    if pw_file:
        candidates.append(Path(pw_file).read_text().splitlines()[0].strip())
    candidates.append("")
    seen: set[str] = set()
    for password in candidates:
        if password in seen:
            continue
        seen.add(password)
        try:
            acct = Account.from_key(Account.decrypt(keyfile, password))
        except Exception:
            continue
        assert acct.address == expected
        return acct
    raise SystemExit("could not decrypt keystore with configured passwords")


def _artifact(name: str):
    path = OUT_DIR / f"{name}.sol" / f"{name}.json"
    if not path.exists():
        raise SystemExit(f"artifact missing: {path} — run `forge build` first")
    data = json.loads(path.read_text())
    return data["abi"], data["bytecode"]["object"]


def _deploy(w3: Web3, acct, abi, bytecode, *args):
    contract = w3.eth.contract(abi=abi, bytecode=bytecode)
    tx = contract.constructor(*args).build_transaction(
        {
            "from": acct.address,
            "nonce": w3.eth.get_transaction_count(acct.address),
            "gasPrice": w3.eth.gas_price,
        }
    )
    tx["gas"] = int(_with_retry(lambda: w3.eth.estimate_gas(tx)) * 1.3) + 100_000
    signed = w3.eth.account.sign_transaction(tx, acct.key)
    txhash = _with_retry(lambda: w3.eth.send_raw_transaction(signed.raw_transaction))
    receipt = _with_retry(lambda: w3.eth.wait_for_transaction_receipt(txhash, timeout=300))
    assert receipt.status == 1, f"deploy reverted: {txhash.hex()}"
    print(f"deployed tx {txhash.hex()} at {receipt.contractAddress}")
    return receipt.contractAddress


def main() -> None:
    w3 = Web3(Web3.HTTPProvider(RPC))
    _assert_chain(w3)
    acct = _load_account(w3)
    print("deployer:", acct.address)
    print("native balance wei:", w3.eth.get_balance(acct.address))

    manifest: dict = {"chain_id": EXPECTED_CHAIN_ID, "deployer": acct.address}

    def deploy(name, *args):
        abi, bytecode = _artifact(name)
        addr = _deploy(w3, acct, abi, bytecode, *args)
        manifest[name.lower()] = addr
        time.sleep(3)
        return addr

    manifest["wrappedTao"] = deploy("WrappedTAO")
    manifest["taoStakingVault"] = deploy("TaoStakingVault", PRE_STAKING_V2)
    manifest["taoBridge"] = deploy("TaoBridge", PRE_BALANCE_TRANSFER, PRE_BALANCE)
    manifest["taoSubnetOps"] = deploy("TaoSubnetOps", PRE_SUBNET, PRE_NEURON, PRE_CROWDLOAN)
    price = int(os.environ.get("TW_SUB_PRICE_WEI", "10000000000000000"))
    period = int(os.environ.get("TW_SUB_PERIOD_SECONDS", "86400"))
    manifest["taoSubscriptions"] = deploy("TaoSubscriptions", acct.address, price, period)

    samu = os.environ.get("TW_SAMU_ADDRESS", "").strip()
    airdrop_root = os.environ.get("TW_AIRDROP_ROOT", "").strip()
    if airdrop_root:
        if not samu:
            raise SystemExit("TW_SAMU_ADDRESS required when TW_AIRDROP_ROOT is set")
        deadline = int(os.environ.get("TW_AIRDROP_DEADLINE", "0"))
        if deadline == 0:
            raise SystemExit("TW_AIRDROP_DEADLINE required when TW_AIRDROP_ROOT is set")
        manifest["samuAirdrop"] = deploy("SamuAirdrop", samu, airdrop_root, deadline)

    beneficiary = os.environ.get("TW_VESTING_BENEFICIARY", "").strip()
    if beneficiary:
        if not samu:
            raise SystemExit("TW_SAMU_ADDRESS required when TW_VESTING_BENEFICIARY is set")
        start = int(os.environ.get("TW_VESTING_START", str(int(time.time()))))
        cliff = int(os.environ.get("TW_VESTING_CLIFF_SECONDS", "0"))
        duration = int(os.environ.get("TW_VESTING_DURATION_SECONDS", "31536000"))
        revocable = os.environ.get("TW_VESTING_REVOCABLE", "1") == "1"
        manifest["samuVesting"] = deploy(
            "SamuVesting", samu, beneficiary, start, cliff, duration, revocable
        )

    (HERE / "tao-contracts-manifest.json").write_text(json.dumps(manifest, indent=2))
    print("manifest written: tao-contracts-manifest.json")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
