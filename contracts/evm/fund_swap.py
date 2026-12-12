"""Fund the SAMU swap contract with SAMU from the treasury EVM key.

Run interactively in WSL (prompts for the samurai keystore password via
getpass; the password is never stored):

    ~/twenv/bin/python fund_swap.py --amount 100000000

Required env: BITTENSOR_EVM_RPC_URL, BITTENSOR_EVM_CHAIN_ID,
SWAP_MANIFEST, SWAP_TREASURY_KEYSTORE. Amount in whole SAMU.
"""

import argparse
import os
import sys
import json
from getpass import getpass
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
ERC20_ABI = [
    {"inputs": [{"name": "to", "type": "address"}, {"name": "amount", "type": "uint256"}],
     "name": "transfer", "outputs": [{"name": "", "type": "bool"}], "stateMutability": "nonpayable", "type": "function"},
    {"inputs": [{"name": "a", "type": "address"}], "name": "balanceOf",
     "outputs": [{"name": "", "type": "uint256"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}],
     "stateMutability": "view", "type": "function"},
]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--amount", type=float, default=100_000_000, help="whole SAMU to deposit")
    ap.add_argument("--swap", default=os.environ.get("SWAP_MANIFEST", ""), help="swap manifest JSON (env SWAP_MANIFEST)")
    ap.add_argument(
        "--keystore",
        default=os.environ.get("SWAP_TREASURY_KEYSTORE", ""),
        help="treasury EVM keystore file (env SWAP_TREASURY_KEYSTORE)",
    )
    ap.add_argument(
        "--password-file",
        default="",
        help="file containing the keystore password (first line, stripped); "
        "defaults to an interactive getpass prompt with retries",
    )
    args = ap.parse_args()
    if not args.swap:
        raise SystemExit("--swap / SWAP_MANIFEST is required")
    if not args.keystore:
        raise SystemExit("--keystore / SWAP_TREASURY_KEYSTORE is required")

    swap = json.loads(Path(args.swap).read_text())
    samu_addr, swap_addr = swap["samu"], swap["address"]
    keyfile = json.loads(Path(args.keystore).read_text())
    expected = Web3.to_checksum_address(keyfile["address"])
    acct = None
    for attempt in range(1, 4):
        if args.password_file:
            password = Path(args.password_file).read_text().splitlines()[0].strip()
        else:
            password = getpass(f"samurai keystore password (attempt {attempt}): ").strip()
        try:
            acct = Account.from_key(Account.decrypt(keyfile, password))
            break
        except Exception:
            print("MAC mismatch: wrong password for this keystore.")
            if args.password_file:
                raise SystemExit("password-file rejected by keystore; fix the file and rerun")
    if acct is None:
        raise SystemExit("too many failed attempts; keystore left untouched")
    assert acct.address == expected, f"decrypted key {acct.address} != keystore address {expected}"
    print("unlocked:", acct.address)

    w3 = Web3(Web3.HTTPProvider(RPC))
    _assert_chain(w3)
    token = w3.eth.contract(address=Web3.to_checksum_address(samu_addr), abi=ERC20_ABI)
    decimals = token.functions.decimals().call()
    amount = int(args.amount * 10**decimals)
    balance = token.functions.balanceOf(acct.address).call()
    assert balance >= amount, f"treasury balance {balance} < {amount}"

    tx = token.functions.transfer(Web3.to_checksum_address(swap_addr), amount).build_transaction(
        {
            "from": acct.address,
            "nonce": w3.eth.get_transaction_count(acct.address),
            "gas": 200_000,
            "gasPrice": w3.eth.gas_price,
        }
    )
    signed = w3.eth.account.sign_transaction(tx, acct.key)
    txhash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(txhash)
    print("status:", receipt.status, "tx:", txhash.hex())
    print("swap SAMU balance:", token.functions.balanceOf(Web3.to_checksum_address(swap_addr)).call() / 10**decimals)


if __name__ == "__main__":
    main()
