"""Fund the SAMU swap contract with SAMU from the treasury EVM key.

Run interactively in WSL (prompts for the samurai keystore password via
getpass; the password is never stored):

    ~/twenv/bin/python fund_swap.py --amount 100000000

Defaults: swap from ~/tw-round/swap.json, treasury keystore
~/.bittensor/wallets/tracewarden/evmkeys/samurai, amount in whole SAMU.
"""

import argparse
import json
from getpass import getpass
from pathlib import Path

from eth_account import Account
from web3 import Web3

RPC = "https://test.chain.opentensor.ai"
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
    ap.add_argument("--swap", default=str(Path.home() / "tw-round" / "swap.json"))
    ap.add_argument(
        "--keystore",
        default=str(Path.home() / ".bittensor/wallets/tracewarden/evmkeys/samurai"),
    )
    args = ap.parse_args()

    swap = json.loads(Path(args.swap).read_text())
    samu_addr, swap_addr = swap["samu"], swap["address"]
    password = getpass("samurai keystore password: ")
    acct = Account.from_key(Account.decrypt(json.loads(Path(args.keystore).read_text()), password))

    w3 = Web3(Web3.HTTPProvider(RPC))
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
