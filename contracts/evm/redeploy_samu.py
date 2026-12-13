#!/usr/bin/env python3
"""Redeploy SAMU from recorded Forge settings + create pair + seed + swap smoke.

Why: the original testnet SAMU (0x4a9b3ac3...) was built by an unrecorded
early-session toolchain (1430-byte runtime matches no rebuilt variant), so
its bytecode cannot be attested and its 1B supply sits behind the samurai
keystore password. This redeploy uses the pinned foundry.toml profile
(solc 0.8.24, via_ir, optimizer 200) from the dex deployer, making the new
token bytecode-verifiable (verify_contracts.py) and seedable immediately.

Updates dex-manifest.json: samu/pair_samu_wtao point at the new deployment;
superseded addresses are kept in notes. Old SAMU/pair remain on-chain but
are abandoned (testnet only).

Env: BITTENSOR_EVM_RPC_URL, BITTENSOR_EVM_CHAIN_ID, SWAP_DEPLOYER_KEYSTORE,
SWAP_DEPLOYER_PASSWORD or SWAP_PASSWORD_FILE.
Optional: TW_SEED_SAMU (whole SAMU, default 10000), TW_SEED_TAO (default 0.05),
TW_SKIP_SEED=1, TW_SKIP_SWAP=1, TW_SWAP_SAMU (default 100).
"""

from __future__ import annotations

import json
import os
import time
from decimal import Decimal
from pathlib import Path

from web3 import Web3
from web3 import Account

HERE = Path(__file__).resolve().parent


def _retry(fn, attempts=6, delay=8.0):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last = exc
            msg = str(exc)
            if "429" in msg or "Too Many" in msg or "Connection" in msg or "Timeout" in msg:
                time.sleep(delay * (i + 1))
                continue
            raise
    raise last  # type: ignore[misc]


def _require_env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise SystemExit(f"{name} is required")
    return v


RPC = _require_env("BITTENSOR_EVM_RPC_URL")
EXPECTED_CHAIN = int(_require_env("BITTENSOR_EVM_CHAIN_ID"))
KEYSTORE = _require_env("SWAP_DEPLOYER_KEYSTORE")


def _load_account():
    kf = json.loads(Path(KEYSTORE).read_text())
    expected = Web3.to_checksum_address(kf["address"])
    cands = []
    if os.environ.get("SWAP_DEPLOYER_PASSWORD"):
        cands.append(os.environ["SWAP_DEPLOYER_PASSWORD"])
    if os.environ.get("SWAP_PASSWORD_FILE"):
        cands.append(Path(os.environ["SWAP_PASSWORD_FILE"]).read_text().splitlines()[0].strip())
    cands.append("")
    for pw in cands:
        try:
            acct = Account.from_key(Account.decrypt(kf, pw))
            assert acct.address == expected
            return acct
        except Exception:
            continue
    raise SystemExit("could not decrypt keystore")


def _send(w3, acct, fn, value=0):
    tx = fn.build_transaction({
        "from": acct.address,
        "nonce": _retry(lambda: w3.eth.get_transaction_count(acct.address)),
        "gasPrice": _retry(lambda: w3.eth.gas_price),
        "value": value,
    })
    tx["gas"] = int(_retry(lambda: w3.eth.estimate_gas(tx)) * 1.3) + 100_000
    signed = w3.eth.account.sign_transaction(tx, acct.key)
    h = _retry(lambda: w3.eth.send_raw_transaction(signed.raw_transaction))
    r = _retry(lambda: w3.eth.wait_for_transaction_receipt(h, timeout=300))
    assert r.status == 1, f"tx reverted {h.hex()}"
    print("tx", h.hex())
    return r


def main() -> None:
    w3 = Web3(Web3.HTTPProvider(RPC))
    if _retry(lambda: w3.eth.chain_id) != EXPECTED_CHAIN:
        raise SystemExit("chain mismatch — refusing to run")
    acct = _load_account()
    dex = json.loads((HERE / "dex-manifest.json").read_text())
    factory_addr = dex["factory"]
    router_addr = dex["router"]
    wtao_addr = dex["wtao"]
    print("deployer:", acct.address)
    print("native wei:", _retry(lambda: w3.eth.get_balance(acct.address)))

    # 1) Deploy SamuraiToken from the recorded Forge artifact.
    art = json.loads((HERE / "out" / "SamuraiToken.sol" / "SamuraiToken.json").read_text())
    samu_addr = _send(w3, acct, w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"]["object"]).constructor()).contractAddress
    print("new SAMU:", samu_addr)
    samu = w3.eth.contract(address=Web3.to_checksum_address(samu_addr), abi=art["abi"])
    supply = _retry(lambda: samu.functions.totalSupply().call())
    bal = _retry(lambda: samu.functions.balanceOf(acct.address).call())
    assert bal == supply and supply > 0, "deployer must hold full supply"
    print("name/symbol/supply:", _retry(lambda: samu.functions.name().call()),
          _retry(lambda: samu.functions.symbol().call()), supply)

    fac_abi = json.loads((HERE / "out-dex" / "UniswapV2Factory.abi").read_text())
    factory = w3.eth.contract(address=Web3.to_checksum_address(factory_addr), abi=fac_abi)
    pair = _retry(lambda: factory.functions.getPair(Web3.to_checksum_address(samu_addr), Web3.to_checksum_address(wtao_addr)).call())
    if pair == "0x0000000000000000000000000000000000000000":
        _send(w3, acct, factory.functions.createPair(Web3.to_checksum_address(samu_addr), Web3.to_checksum_address(wtao_addr)))
        pair = _retry(lambda: factory.functions.getPair(Web3.to_checksum_address(samu_addr), Web3.to_checksum_address(wtao_addr)).call())
    print("new pair:", pair)

    router_abi = json.loads((HERE / "out-dex" / "UniswapV2Router02.abi").read_text())
    router = w3.eth.contract(address=Web3.to_checksum_address(router_addr), abi=router_abi)
    wtao_abi = json.loads((HERE / "out-dex" / "WETH9.abi").read_text())
    wtao = w3.eth.contract(address=Web3.to_checksum_address(wtao_addr), abi=wtao_abi)
    erc20_abi = [e for e in art["abi"] if e.get("name") in ("approve", "balanceOf")]
    deadline = int(time.time()) + 600

    if os.environ.get("TW_SKIP_SEED", "") != "1":
        seed_samu = int(Decimal(os.environ.get("TW_SEED_SAMU", "10000")) * (10**18))
        seed_tao = int(Decimal(os.environ.get("TW_SEED_TAO", "0.05")) * (10**18))
        _send(w3, acct, wtao.functions.deposit(), value=seed_tao)
        _send(w3, acct, samu.functions.approve(router_addr, seed_samu))
        _send(w3, acct, wtao.functions.approve(router_addr, seed_tao))
        _send(w3, acct, router.functions.addLiquidity(
            Web3.to_checksum_address(samu_addr), Web3.to_checksum_address(wtao_addr),
            seed_samu, seed_tao, 0, 0, acct.address, deadline))
        pair_c = w3.eth.contract(address=Web3.to_checksum_address(pair), abi=[
            {"inputs": [], "name": "getReserves", "outputs": [
                {"name": "r0", "type": "uint112"}, {"name": "r1", "type": "uint112"},
                {"name": "t", "type": "uint32"}], "stateMutability": "view", "type": "function"}])
        print("reserves (token0,token1):", _retry(lambda: pair_c.functions.getReserves().call()))
    else:
        seed_samu, seed_tao = 0, 0

    if os.environ.get("TW_SKIP_SWAP", "") != "1" and os.environ.get("TW_SKIP_SEED", "") != "1":
        swap_amt = int(Decimal(os.environ.get("TW_SWAP_SAMU", "100")) * (10**18))
        before = _retry(lambda: wtao.functions.balanceOf(acct.address).call())
        _send(w3, acct, samu.functions.approve(router_addr, swap_amt))
        _send(w3, acct, router.functions.swapExactTokensForTokens(
            swap_amt, 0, [Web3.to_checksum_address(samu_addr), Web3.to_checksum_address(wtao_addr)],
            acct.address, deadline))
        after = _retry(lambda: wtao.functions.balanceOf(acct.address).call())
        print(f"swap smoke: WTAO before={before} after={after} delta={after - before}")

    dex["samu_superseded"] = dex.get("samu", "")
    dex["pair_samu_wtao_superseded"] = dex.get("pair_samu_wtao", "")
    dex["samu"] = samu_addr
    dex["pair_samu_wtao"] = pair
    dex["samu_settings"] = "solc 0.8.24 via_ir optimizer_runs=200 (forge foundry.toml, recorded 2026-12-13)"
    notes = dex.get("notes", [])
    notes.append(
        "2026-12-13: SAMU redeployed from recorded settings by dex deployer "
        f"({samu_addr}); unrecorded-build SAMU {dex['samu_superseded']} and its pair "
        f"{dex['pair_samu_wtao_superseded']} superseded/abandoned. New pair seeded "
        f"({seed_samu} SAMU-wei / {seed_tao} WTAO-wei) via deploy_dex router flow."
    )
    dex["notes"] = notes
    (HERE / "dex-manifest.json").write_text(json.dumps(dex, indent=2))
    print("dex-manifest.json updated:", samu_addr, pair)


if __name__ == "__main__":
    main()
