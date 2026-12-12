"""End-to-end smoke test for the SAMU swap contract (Subtensor EVM testnet, 945).

Funded prerequisite: the treasury (samurai keystore) must have deposited SAMU
inventory first — run fund_swap.py once.

Buys SAMU with native TAO from the deployer key, then sells part of it back,
verifying both directions of the fixed-rate 1 TAO <-> 1,000,000 SAMU market:

    ~/twenv/bin/python /mnt/c/TRACEWARDEN/contracts/evm/swap_smoke_test.py
    ~/twenv/bin/python /mnt/c/TRACEWARDEN/contracts/evm/swap_smoke_test.py --buy-tao 0.002 --sell-frac 0.5

Credentials come from env, never from this transcript:
  - BITTENSOR_EVM_RPC_URL / BITTENSOR_EVM_CHAIN_ID (fail-closed chain assert)
  - SWAP_MANIFEST, SWAP_DEPLOYER_KEYSTORE (swap owner), SWAP_PASSWORD_FILE (first line)
"""

import argparse
import json
import os
import sys
from pathlib import Path

from eth_account import Account
from web3 import Web3

def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"{name} is required (no hardcoded defaults)")
    return value


RPC = _require_env("BITTENSOR_EVM_RPC_URL")
EXPECTED_CHAIN_ID = int(_require_env("BITTENSOR_EVM_CHAIN_ID"))


def _assert_chain(w3: Web3) -> None:
    actual = w3.eth.chain_id
    if actual != EXPECTED_CHAIN_ID:
        raise SystemExit(
            f"chain mismatch: RPC reports chain {actual}, expected {EXPECTED_CHAIN_ID} — refusing to run"
        )
SWAP_META = Path(_require_env("SWAP_MANIFEST"))
DEPLOYER_KEYSTORE = Path(_require_env("SWAP_DEPLOYER_KEYSTORE"))
DEPLOYER_PW = Path(_require_env("SWAP_PASSWORD_FILE"))

ERC20_ABI = [
    {"inputs": [{"name": "a", "type": "address"}], "name": "balanceOf",
     "outputs": [{"name": "", "type": "uint256"}], "stateMutability": "view", "type": "function"},
    {"inputs": [{"name": "spender", "type": "address"}, {"name": "amount", "type": "uint256"}],
     "name": "approve", "outputs": [{"name": "", "type": "bool"}],
     "stateMutability": "nonpayable", "type": "function"},
]
SWAP_ABI = [
    {"stateMutability": "payable", "type": "function", "name": "buy",
     "inputs": [], "outputs": []},
    {"stateMutability": "nonpayable", "type": "function", "name": "sell",
     "inputs": [{"name": "samuAmount", "type": "uint256"}], "outputs": []},
    {"stateMutability": "view", "type": "function", "name": "samuPerTao",
     "inputs": [], "outputs": [{"name": "", "type": "uint256"}]},
]


def send(w3, acct, fn, gas):
    tx = fn.build_transaction({
        "from": acct.address,
        "nonce": w3.eth.get_transaction_count(acct.address),
        "gas": gas,
        "gasPrice": w3.eth.gas_price,
    })
    signed = w3.eth.account.sign_transaction(tx, acct.key)
    txhash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(txhash)
    assert receipt.status == 1, f"tx reverted: {txhash.hex()}"
    return txhash.hex()


def balances(w3, samu, who):
    """Raw wei/uint balances — arithmetic stays in integers; format on print."""
    return {
        "native_wei": w3.eth.get_balance(who),
        "samu_wei": samu.functions.balanceOf(who).call(),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--buy-tao", type=float, default=0.001, help="native TAO to spend on buy()")
    ap.add_argument("--sell-frac", type=float, default=0.5, help="fraction of bought SAMU to sell back")
    args = ap.parse_args()

    swap_meta = json.loads(SWAP_META.read_text())
    swap_addr = Web3.to_checksum_address(swap_meta["address"])
    samu_addr = Web3.to_checksum_address(swap_meta["samu"])

    keystore = json.loads(DEPLOYER_KEYSTORE.read_text())
    password = DEPLOYER_PW.read_text().splitlines()[0].strip()
    acct = Account.from_key(Account.decrypt(keystore, password))
    w3 = Web3(Web3.HTTPProvider(RPC))
    _assert_chain(w3)
    samu = w3.eth.contract(address=samu_addr, abi=ERC20_ABI)
    swap = w3.eth.contract(address=swap_addr, abi=SWAP_ABI)

    rate = swap.functions.samuPerTao().call()
    print(f"swap {swap_addr}  rate {rate:,} SAMU/TAO  (chain {w3.eth.chain_id})")

    pre_buyer = balances(w3, samu, acct.address)
    pre_swap = balances(w3, samu, swap_addr)
    print(f"before  buyer τ{pre_buyer['native_wei']/1e18:.6f} {pre_buyer['samu_wei']/1e18:,.0f} SAMU | "
          f"swap τ{pre_swap['native_wei']/1e18:.6f} {pre_swap['samu_wei']/1e18:,.0f} SAMU")

    # --- BUY: pay native TAO, receive SAMU ---
    tao_in = int(args.buy_tao * 1e18)
    want = tao_in * rate // 1e18
    assert pre_swap["samu_wei"] >= want, "swap inventory too low — run fund_swap.py first"
    buy_tx = swap.functions.buy().build_transaction({
        "from": acct.address,
        "nonce": w3.eth.get_transaction_count(acct.address),
        "value": tao_in,
        "gas": 150_000,
        "gasPrice": w3.eth.gas_price,
    })
    signed = w3.eth.account.sign_transaction(buy_tx, acct.key)
    h = w3.eth.send_raw_transaction(signed.raw_transaction)
    r = w3.eth.wait_for_transaction_receipt(h)
    assert r.status == 1, "buy() reverted"
    print(f"BUY  ok tx {h.hex()}  paid τ{tao_in/1e18:.6f}")

    post_buy = balances(w3, samu, acct.address)
    bought = post_buy["samu_wei"] - pre_buyer["samu_wei"]
    assert bought >= want, f"buy paid {bought/1e18:,.0f} SAMU, expected ≥ {want/1e18:,.0f}"
    print(f"       received {bought/1e18:,.0f} SAMU  (swap SAMU now "
          f"{samu.functions.balanceOf(swap_addr).call()/1e18:,.0f})")

    # --- SELL: approve then return part of it for native TAO ---
    sell_amt = bought * 1 // 2 if args.sell_frac == 0.5 else int(bought * args.sell_frac)
    assert sell_amt > 0
    txh = send(w3, acct, samu.functions.approve(swap_addr, sell_amt), 100_000)
    print(f"APPROVE ok tx {txh}")
    pre_sell = balances(w3, samu, acct.address)
    pre_swap_sell = w3.eth.get_balance(swap_addr)
    txh = send(w3, acct, swap.functions.sell(sell_amt), 200_000)
    print(f"SELL ok tx {txh}  returned {sell_amt/1e18:,.0f} SAMU")

    # Payout = the contract's native balance drop (buyer net-of-gas is noisy).
    post_swap_sell = w3.eth.get_balance(swap_addr)
    got = pre_swap_sell - post_swap_sell
    expect = sell_amt / rate
    assert got >= expect * 0.999, f"sell paid τ{got/1e18:.6f}, expected ≈τ{expect:.6f}"
    print(f"       swap paid out τ{got/1e18:.6f}  (expected ≈τ{expect:.6f}; "
          f"buyer net incl. gas: {(w3.eth.get_balance(acct.address) - pre_sell['native_wei'])/1e18:+.6f} τ)")

    fin_buyer = balances(w3, samu, acct.address)
    fin_swap = balances(w3, samu, swap_addr)
    print(f"after   buyer τ{fin_buyer['native_wei']/1e18:.6f} {fin_buyer['samu_wei']/1e18:,.0f} SAMU | "
          f"swap τ{fin_swap['native_wei']/1e18:.6f} {fin_swap['samu_wei']/1e18:,.0f} SAMU")
    print("E2E OK: buy and sell both clear at the fixed rate.")


if __name__ == "__main__":
    main()
