#!/usr/bin/env python3
"""Deploy a Uniswap-V2-style DEX (WTAO + Factory + Router02) and seed a
SAMU/WTAO pool on Bittensor EVM (chain 945 testnet rehearsal, 964 mainnet).

Env (all required, no hard-coded chain/key defaults):
  BITTENSOR_EVM_RPC_URL        e.g. https://test.chain.opentensor.ai (945)
                               or https://lite.chain.opentensor.ai (964)
  BITTENSOR_EVM_CHAIN_ID       expected chain id; script refuses on mismatch
  SWAP_DEPLOYER_KEYSTORE       EVM keystore JSON path (the SAMU deployer)
  SWAP_DEPLOYER_PASSWORD       keystore password (or SWAP_PASSWORD_FILE)
  SWAP_SAMU_ADDRESS            deployed SAMU ERC20 address
  TW_LIQUIDITY_SAMU            whole SAMU to seed (default 10000)
  TW_LIQUIDITY_WTAO_WEI       WTAO wei to seed (default 0.05 TAO)

Artifacts expected in ./out-dex (WETH9, UniswapV2Factory,
UniswapV2Router02 .bin/.abi from solc 0.6.6 / 0.5.16 builds).
Writes ./dex-manifest.json with deployed addresses.
"""

from __future__ import annotations

import json
import os
import sys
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
SAMU_ADDRESS = _require_env("SWAP_SAMU_ADDRESS")
LIQUIDITY_SAMU = float(os.environ.get("TW_LIQUIDITY_SAMU", "10000"))
LIQUIDITY_WTAO_WEI = int(os.environ.get("TW_LIQUIDITY_WTAO_WEI", "50000000000000000"))
HERE = Path(__file__).resolve().parent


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
    abi = json.loads((HERE / "out-dex" / f"{name}.abi").read_text())
    bytecode = (HERE / "out-dex" / f"{name}.bin").read_text().strip()
    return abi, bytecode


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


def _send(w3: Web3, acct, fn, value: int = 0):
    tx = fn.build_transaction(
        {
            "from": acct.address,
            "nonce": w3.eth.get_transaction_count(acct.address),
            "gasPrice": w3.eth.gas_price,
            "value": value,
        }
    )
    tx["gas"] = int(_with_retry(lambda: w3.eth.estimate_gas(tx)) * 1.3) + 100_000
    signed = w3.eth.account.sign_transaction(tx, acct.key)
    txhash = _with_retry(lambda: w3.eth.send_raw_transaction(signed.raw_transaction))
    receipt = _with_retry(lambda: w3.eth.wait_for_transaction_receipt(txhash, timeout=300))
    assert receipt.status == 1, f"tx reverted: {txhash.hex()}"
    return txhash.hex()


def main() -> None:
    w3 = Web3(Web3.HTTPProvider(RPC))
    _assert_chain(w3)
    acct = _load_account(w3)
    print("deployer:", acct.address)
    balance = w3.eth.get_balance(acct.address)
    print("native balance wei:", balance)
    assert balance > LIQUIDITY_WTAO_WEI, "insufficient native TAO for liquidity seed"

    wtao_abi, wtao_bin = _artifact("WETH9")
    wtao = _deploy(w3, acct, wtao_abi, wtao_bin)
    fac_abi, fac_bin = _artifact("UniswapV2Factory")
    factory = _deploy(w3, acct, fac_abi, fac_bin, acct.address)
    rtr_abi, rtr_bin = _artifact("UniswapV2Router02")
    router = _deploy(w3, acct, rtr_abi, rtr_bin, factory, wtao)

    factory_c = w3.eth.contract(address=Web3.to_checksum_address(factory), abi=fac_abi)
    samu = Web3.to_checksum_address(SAMU_ADDRESS)
    wtao_c = w3.eth.contract(address=Web3.to_checksum_address(wtao), abi=wtao_abi)
    print("createPair:", _send(w3, acct, factory_c.functions.createPair(samu, wtao)))
    pair = factory_c.functions.getPair(samu, wtao).call()
    print("pair:", pair)

    seeded = False
    reserves = []
    if os.environ.get("TW_SKIP_LIQUIDITY", "") == "1":
        print("TW_SKIP_LIQUIDITY=1 — deploying DEX + pair only, skipping pool seed")
        manifest = {
            "chain_id": EXPECTED_CHAIN_ID,
            "wtao": wtao,
            "factory": factory,
            "router": router,
            "pair_samu_wtao": pair,
            "samu": samu,
            "deployer": acct.address,
            "seeded": seeded,
        }
        (HERE / "dex-manifest.json").write_text(json.dumps(manifest, indent=2))
        print("manifest written: dex-manifest.json")
        return

    print("wrap:", _send(w3, acct, wtao_c.functions.deposit(), value=LIQUIDITY_WTAO_WEI))
    token_abi = [e for e in wtao_abi if e.get("name") in ("approve", "balanceOf")]
    samu_c = w3.eth.contract(address=samu, abi=token_abi)
    samu_amount = int(LIQUIDITY_SAMU * 10**18)
    print("approve SAMU:", _send(w3, acct, samu_c.functions.approve(router, samu_amount)))
    print("approve WTAO:", _send(w3, acct, wtao_c.functions.approve(router, LIQUIDITY_WTAO_WEI)))
    router_c = w3.eth.contract(address=Web3.to_checksum_address(router), abi=rtr_abi)
    deadline = int(time.time()) + 600
    txh = _send(
        w3,
        acct,
        router_c.functions.addLiquidity(
            samu, wtao, samu_amount, LIQUIDITY_WTAO_WEI, 0, 0, acct.address, deadline
        ),
    )
    print("addLiquidity:", txh)
    seeded = True
    pair_c = w3.eth.contract(address=Web3.to_checksum_address(pair), abi=[e for e in fac_abi if e.get("name") == "getReserves"] or [
        {"inputs": [], "name": "getReserves", "outputs": [
            {"name": "reserve0", "type": "uint112"},
            {"name": "reserve1", "type": "uint112"},
            {"name": "blockTimestampLast", "type": "uint32"}],
         "stateMutability": "view", "type": "function"},
    ])
    reserves = pair_c.functions.getReserves().call()
    print("reserves:", reserves)
    manifest = {
        "chain_id": EXPECTED_CHAIN_ID,
        "wtao": wtao,
        "factory": factory,
        "router": router,
        "pair_samu_wtao": pair,
        "samu": samu,
        "deployer": acct.address,
        "seed_samu_whole": LIQUIDITY_SAMU,
        "seed_wtao_wei": LIQUIDITY_WTAO_WEI,
        "seeded": seeded,
        "reserves": reserves,
    }
    (HERE / "dex-manifest.json").write_text(json.dumps(manifest, indent=2))
    print("manifest written: dex-manifest.json")


if __name__ == "__main__":
    main()
