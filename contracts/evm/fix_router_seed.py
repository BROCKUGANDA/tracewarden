#!/usr/bin/env python3
"""Patch Router02's pair init-code hash to OUR factory's pair hash, redeploy
Router02, seed the new SAMU/WTAO pair, swap-smoke, and finalize dex-manifest.

Background: the vendored Router02 hardcodes the canonical Uniswap pair init
hash (0x96e08ac4...), but our Factory's pairs hash to
keccak256(our UniswapV2Pair creation code) = 0x0de0225b..., so the router's
pairFor() computed wrong addresses and addLiquidity reverted bare.
This script patches lib/v2-periphery/contracts/libraries/UniswapV2Library.sol
to our hash (verified: CREATE2(factory, salt, our_hash) == deployed pair),
recompiles Router02 (solc 0.6.6), redeploys it, seeds liquidity and swaps.

Env: BITTENSOR_EVM_RPC_URL, BITTENSOR_EVM_CHAIN_ID, SWAP_DEPLOYER_KEYSTORE,
SWAP_DEPLOYER_PASSWORD or SWAP_PASSWORD_FILE. Optional TW_SEED_SAMU,
TW_SEED_TAO, TW_SWAP_SAMU, TW_SKIP_SWAP=1.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from decimal import Decimal
from pathlib import Path

from web3 import Web3
from web3 import Account

HERE = Path(__file__).resolve().parent
NEW_SAMU = Web3.to_checksum_address("0x1cF68b97Ec6b85a8BBB5623098642D18Da369369")
NEW_PAIR = Web3.to_checksum_address("0x0dD8c8e2ae65CEA8a1660154eaBb3c1985025Dc1")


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


def _load_account():
    kf = json.loads(Path(os.environ["SWAP_DEPLOYER_KEYSTORE"]).read_text())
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


def _patch_and_compile() -> str:
    lib_path = HERE / "lib" / "v2-periphery" / "contracts" / "libraries" / "UniswapV2Library.sol"
    pair_bin = (HERE / "out-dex" / "UniswapV2Pair.bin").read_text()
    creation = bytes.fromhex(re.sub(r"[^0-9a-fA-F]", "", pair_bin))
    our_hash = Web3.keccak(creation).hex()
    text = lib_path.read_text()
    new_text, n = re.subn(r"hex'([0-9a-fA-F]{64})'", f"hex'{our_hash}'", text)
    if n == 0:
        raise SystemExit("canonical init hash literal not found in UniswapV2Library.sol")
    lib_path.write_text(new_text)
    print(f"patched UniswapV2Library init hash -> {our_hash} ({n} site)")
    solc = Path.home() / ".solcx" / "solc-v0.6.6" / "solc.exe"
    if not solc.exists():
        raise SystemExit(f"solc 0.6.6 not found at {solc} (run solcx install first)")
    allow = str((HERE / "lib").resolve()).replace("\\", "/")
    cmd = [
        str(solc), "--bin", "--abi", "--optimize", "--overwrite",
        "-o", str(HERE / "out-dex"), "--allow-paths", allow,
        "@uniswap/v2-core/=lib/@uniswap/v2-core/",
        "@uniswap/lib/=lib/@uniswap/lib/",
        "lib/v2-periphery/contracts/UniswapV2Router02.sol",
    ]
    proc = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise SystemExit(f"Router02 compile failed: {proc.stderr[-400:]}")
    print("Router02 recompiled")
    return our_hash


def main() -> None:
    w3 = Web3(Web3.HTTPProvider(os.environ["BITTENSOR_EVM_RPC_URL"]))
    if _retry(lambda: w3.eth.chain_id) != int(os.environ["BITTENSOR_EVM_CHAIN_ID"]):
        raise SystemExit("chain mismatch")
    acct = _load_account()
    dex = json.loads((HERE / "dex-manifest.json").read_text())
    our_hash = _patch_and_compile()

    router_abi = json.loads((HERE / "out-dex" / "UniswapV2Router02.abi").read_text())
    router_bin = (HERE / "out-dex" / "UniswapV2Router02.bin").read_text().strip()
    factory_addr = dex["factory"]
    wtao_addr = dex["wtao"]
    c = w3.eth.contract(abi=router_abi, bytecode=router_bin)
    new_router = _send(w3, acct, c.constructor(Web3.to_checksum_address(factory_addr), Web3.to_checksum_address(wtao_addr))).contractAddress
    print("new router:", new_router)
    time.sleep(3)

    router = w3.eth.contract(address=Web3.to_checksum_address(new_router), abi=router_abi)
    samu_abi = json.loads((HERE / "out" / "SamuraiToken.sol" / "SamuraiToken.json").read_text())["abi"]
    samu = w3.eth.contract(address=NEW_SAMU, abi=[e for e in samu_abi if e.get("name") in ("approve", "balanceOf")])
    wtao_abi = json.loads((HERE / "out-dex" / "WETH9.abi").read_text())
    wtao = w3.eth.contract(address=Web3.to_checksum_address(wtao_addr), abi=wtao_abi)
    seed_samu = int(Decimal(os.environ.get("TW_SEED_SAMU", "10000")) * (10**18))
    seed_tao = int(Decimal(os.environ.get("TW_SEED_TAO", "0.05")) * (10**18))
    held = _retry(lambda: wtao.functions.balanceOf(acct.address).call())
    if seed_tao > held:
        _send(w3, acct, wtao.functions.deposit(), value=seed_tao - held)
    _send(w3, acct, samu.functions.approve(new_router, seed_samu))
    _send(w3, acct, wtao.functions.approve(new_router, seed_tao))
    deadline = int(time.time()) + 600
    _send(w3, acct, router.functions.addLiquidity(
        NEW_SAMU, Web3.to_checksum_address(wtao_addr), seed_samu, seed_tao, 0, 0, acct.address, deadline))
    print("seeded reserves check next")

    if os.environ.get("TW_SKIP_SWAP", "") != "1":
        swap_amt = int(Decimal(os.environ.get("TW_SWAP_SAMU", "100")) * (10**18))
        before = _retry(lambda: wtao.functions.balanceOf(acct.address).call())
        _send(w3, acct, samu.functions.approve(new_router, swap_amt))
        _send(w3, acct, router.functions.swapExactTokensForTokens(
            swap_amt, 0, [NEW_SAMU, Web3.to_checksum_address(wtao_addr)], acct.address, deadline))
        after = _retry(lambda: wtao.functions.balanceOf(acct.address).call())
        print(f"swap smoke: WTAO before={before} after={after} delta={after - before}")

    dex["router_superseded"] = dex.get("router", "")
    dex["router"] = new_router
    dex["samu_superseded"] = dex.get("samu", "")
    dex["pair_samu_wtao_superseded"] = dex.get("pair_samu_wtao", "")
    dex["samu"] = NEW_SAMU
    dex["pair_samu_wtao"] = NEW_PAIR
    dex["samu_settings"] = "solc 0.8.24 via_ir optimizer_runs=200 (forge foundry.toml, recorded 2026-12-13)"
    dex["router_init_hash"] = our_hash
    notes = dex.get("notes", [])
    notes.append(
        "2026-12-13: Router02 init-hash patched to this factory's pair hash "
        f"({our_hash}), recompiled (solc 0.6.6) and redeployed ({new_router}); "
        f"canonical-hash router {dex['router_superseded']} superseded (its pairFor "
        "computed wrong pair addresses). SAMU redeployed from recorded settings "
        f"({NEW_SAMU}, superseding {dex['samu_superseded']}); new pair {NEW_PAIR} "
        f"seeded {seed_samu} SAMU-wei / {seed_tao} WTAO-wei."
    )
    dex["notes"] = notes
    (HERE / "dex-manifest.json").write_text(json.dumps(dex, indent=2))
    print("dex-manifest.json updated")


if __name__ == "__main__":
    main()
