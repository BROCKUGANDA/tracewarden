"""Set the SamuSwap rate. Owner-only (swap owner = the deployer key).

The deployed buy()/sell() math divides by 1e18, so `samuPerTao` must be
stored as SAMU-wei per TAO-wei scaled by 1e18: rate 1e24 == 1,000,000
whole SAMU per 1 TAO. buy: value*1e24/1e18 = value*1e6 wei SAMU per wei
TAO; sell: samu_wei/1e6 wei TAO. Both directions exact at 1e24.

    ~/twenv/bin/python /mnt/c/TRACEWARDEN/contracts/evm/set_swap_rate.py
"""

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
RATE = 10**24  # 1,000,000 whole SAMU per whole TAO under the /1e18 contract math

SWAP_ABI = [
    {"stateMutability": "nonpayable", "type": "function", "name": "setRate",
     "inputs": [{"name": "samuPerTao_", "type": "uint256"}], "outputs": []},
    {"stateMutability": "view", "type": "function", "name": "samuPerTao",
     "inputs": [], "outputs": [{"name": "", "type": "uint256"}]},
]


def main() -> None:
    swap_meta = json.loads(SWAP_META.read_text())
    swap_addr = Web3.to_checksum_address(swap_meta["address"])
    keystore = json.loads(DEPLOYER_KEYSTORE.read_text())
    password = DEPLOYER_PW.read_text().splitlines()[0].strip()
    acct = Account.from_key(Account.decrypt(keystore, password))

    w3 = Web3(Web3.HTTPProvider(RPC))
    _assert_chain(w3)
    swap = w3.eth.contract(address=swap_addr, abi=SWAP_ABI)
    print("current rate:", swap.functions.samuPerTao().call())
    tx = swap.functions.setRate(RATE).build_transaction({
        "from": acct.address,
        "nonce": w3.eth.get_transaction_count(acct.address),
        "gas": 80_000,
        "gasPrice": w3.eth.gas_price,
    })
    signed = w3.eth.account.sign_transaction(tx, acct.key)
    h = w3.eth.send_raw_transaction(signed.raw_transaction)
    r = w3.eth.wait_for_transaction_receipt(h)
    assert r.status == 1, "setRate reverted"
    print("setRate tx:", h.hex())
    print("new rate:", swap.functions.samuPerTao().call(),
          f"(= {RATE // 10**18:,} whole SAMU per TAO)")


if __name__ == "__main__":
    main()
