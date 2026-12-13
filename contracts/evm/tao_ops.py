#!/usr/bin/env python3
"""TAO operations CLI for Bittensor EVM (945 testnet / 964 mainnet).

Every money-moving transaction path, env-driven (no hard-coded chain/key):

  transfer          native TAO transfer
  wrap / unwrap     WrappedTAO deposit/withdraw
  bridge-all        balance-transfer precompile transferAll (EOA mirror -> ss58)
  bridge-amount     balance-transfer precompile transferKeepAlive (rao amount)
  stake / unstake   staking-v2 precompile addStake/removeStake (or --via-vault)
  move-stake        staking-v2 moveStake
  show-stake        staking-v2 getStake view
  register-burn     neuron burnedRegister (paid miner registration)
  register-subnet   subnet registerNetwork (dynamic lock rides msg.value)
  set-weights       neuron setWeights
  crowdloan         crowdloan contribute
  swap              Router02 swapExactTokensForTokens (SAMU/WTAO pair)
  add-liquidity     Router02 addLiquidity (+ auto-wrap)
  remove-liquidity  Router02 removeLiquidity
  sub-deposit       TaoSubscriptions subscribe
  sub-claim         TaoSubscriptions claimFor (merchant)
  sub-cancel        TaoSubscriptions cancel
  airdrop-claim     SamuAirdrop claim (if deployed)
  vesting-release   SamuVesting release (if deployed)

Env: BITTENSOR_EVM_RPC_URL, BITTENSOR_EVM_CHAIN_ID, SWAP_DEPLOYER_KEYSTORE,
SWAP_DEPLOYER_PASSWORD or SWAP_PASSWORD_FILE. Addresses come from
tao-contracts-manifest.json / dex-manifest.json next to this script
(--wtao / --router / --samu overrides available where relevant).
Hotkeys: --hotkey-ss58 A... or --hotkey-hex 0x<64 hex>.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from decimal import Decimal
from pathlib import Path

from web3 import Web3
from web3 import Account

HERE = Path(__file__).resolve().parent


def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"{name} is required (no hard-coded defaults)")
    return value


RPC = _require_env("BITTENSOR_EVM_RPC_URL")
EXPECTED_CHAIN_ID = int(_require_env("BITTENSOR_EVM_CHAIN_ID"))
KEYSTORE_PATH = _require_env("SWAP_DEPLOYER_KEYSTORE")


def _with_retry(fn, attempts: int = 6, delay: float = 8.0):
    last_exc = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            msg = str(exc)
            if "429" in msg or "Too Many Requests" in msg or "Connection" in msg or "Timeout" in msg:
                wait = delay * (i + 1)
                print(f"RPC throttled ({type(exc).__name__}); retrying in {wait:.0f}s")
                time.sleep(wait)
                continue
            raise
    raise last_exc  # type: ignore[misc]


def _pre(index: int) -> str:
    return Web3.to_checksum_address("0x%040x" % index)


PRECOMPIILES = {
    "balanceTransfer": (_pre(2048), "balanceTransfer.json"),
    "stakingV2": (_pre(2053), "stakingV2.json"),
    "subnet": (_pre(2051), "subnet.json"),
    "neuron": (_pre(2052), "neuron.json"),
    "crowdloan": (_pre(2057), "crowdloan.json"),
    "balance": (_pre(2062), "balance.json"),
    "addressMapping": (_pre(2060), "addressMapping.json"),
}

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def ss58_to_account_id(s: str) -> bytes:
    """Decode an ss58 address (generic substrate format) to its 32-byte id.

    Length-checked decode only: the 2-byte checksum is NOT verified
    (extraction itself is verified against known vectors — miner1 hotkey
    and dev-account Alice — in the testnet smoke run). Double-check the
    address string before bridging funds if you typed it by hand.
    """
    pad = len(s) - len(s.lstrip("1"))
    n = 0
    for c in s:
        if c not in _B58:
            raise SystemExit(f"invalid base58 character {c!r} in ss58 address")
        n = n * 58 + _B58.index(c)
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n > 0 else b""
    payload = b"\x00" * pad + body
    if len(payload) not in (35, 36):
        raise SystemExit(f"ss58 payload must be 35 or 36 bytes, got {len(payload)}")
    # 35 bytes = 1-byte format prefix; 36 bytes = 2-byte format prefix
    return payload[2:34] if len(payload) == 36 else payload[1:33]


def _bytes32_arg(ss58: str, hexv: str, label: str) -> str:
    if hexv:
        h = hexv[2:] if hexv.startswith("0x") else hexv
        if len(h) != 64:
            raise SystemExit(f"{label} hex must be 64 hex chars (32 bytes)")
        return "0x" + h.lower()
    if ss58:
        return "0x" + ss58_to_account_id(ss58).hex()
    raise SystemExit(f"{label}: pass --{label}-ss58 or --{label}-hex")


def _wei(amount: str) -> int:
    return int(Decimal(amount) * (10**18))


def _rao_from_wei(wei: int) -> int:
    return wei // (10**9)


def _load_manifest(name: str) -> dict:
    path = HERE / name
    if path.exists():
        return json.loads(path.read_text())
    return {}


TAO_MANIFEST = _load_manifest("tao-contracts-manifest.json")
DEX_MANIFEST = _load_manifest("dex-manifest.json")


def _manifest_addr(manifest: dict, *keys: str) -> str:
    for k in keys:
        v = manifest.get(k)
        if v:
            return v
    return ""


def _assert_chain(w3: Web3) -> None:
    actual = w3.eth.chain_id
    if actual != EXPECTED_CHAIN_ID:
        raise SystemExit(
            f"chain mismatch: RPC reports chain {actual}, expected {EXPECTED_CHAIN_ID} — refusing to run"
        )


def _load_account():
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


def _forge_abi(name: str):
    path = HERE / "out" / f"{name}.sol" / f"{name}.json"
    if not path.exists():
        raise SystemExit(f"forge artifact missing: {path} — run `forge build` first")
    return json.loads(path.read_text())["abi"]


def _pre_contract(w3: Web3, key: str):
    addr, abi_file = PRECOMPIILES[key]
    abi = json.loads((HERE / "abi" / abi_file).read_text())
    return w3.eth.contract(address=addr, abi=abi)


def _contract(w3: Web3, addr: str, abi):
    return w3.eth.contract(address=Web3.to_checksum_address(addr), abi=abi)


def _send(w3: Web3, acct, fn, value: int = 0) -> str:
    """Build, sign, broadcast, await one tx; returns tx hash hex."""
    tx = fn.build_transaction(
        {
            "from": acct.address,
            "nonce": _with_retry(lambda: w3.eth.get_transaction_count(acct.address)),
            "gasPrice": _with_retry(lambda: w3.eth.gas_price),
            "value": value,
        }
    )
    tx["gas"] = int(_with_retry(lambda: w3.eth.estimate_gas(tx)) * 1.3) + 100_000
    signed = w3.eth.account.sign_transaction(tx, acct.key)
    txhash = _with_retry(lambda: w3.eth.send_raw_transaction(signed.raw_transaction))
    receipt = _with_retry(lambda: w3.eth.wait_for_transaction_receipt(txhash, timeout=300))
    assert receipt.status == 1, f"tx reverted: {txhash.hex()}"
    print(f"tx {txhash.hex()} status 1")
    return txhash.hex()


def _call(fn):
    # All call sites pass a zero-arg lambda performing the .call().
    return _with_retry(fn)


def _wtao_addr(args) -> str:
    override = getattr(args, "wtao", "") or ""
    addr = override or _manifest_addr(TAO_MANIFEST, "wrappedTao", "wrappedtao") or DEX_MANIFEST.get("wtao", "")
    if not addr:
        raise SystemExit("WrappedTAO address unknown: deploy scripts first or pass --wtao")
    return addr


def _router_addr(args) -> str:
    override = getattr(args, "router", "") or ""
    addr = override or DEX_MANIFEST.get("router", "")
    if not addr:
        raise SystemExit("Router02 address unknown: run deploy_dex.py first or pass --router")
    return addr


def _samu_addr(args) -> str:
    override = getattr(args, "samu", "") or ""
    addr = override or DEX_MANIFEST.get("samu", "")
    if not addr:
        raise SystemExit("SAMU address unknown: pass --samu")
    return addr


def _router_abi():
    path = HERE / "out-dex" / "UniswapV2Router02.abi"
    if not path.exists():
        raise SystemExit(f"router ABI missing: {path} (build via out-dex artifacts)")
    return json.loads(path.read_text())


def _erc20_abi():
    return [
        {"inputs": [{"name": "a", "type": "address"}], "name": "balanceOf",
         "outputs": [{"name": "", "type": "uint256"}], "stateMutability": "view", "type": "function"},
        {"inputs": [{"name": "spender", "type": "address"}, {"name": "amt", "type": "uint256"}],
         "name": "approve", "outputs": [{"name": "", "type": "bool"}], "stateMutability": "nonpayable", "type": "function"},
        {"inputs": [{"name": "o", "type": "address"}, {"name": "s", "type": "address"}],
         "name": "allowance", "outputs": [{"name": "", "type": "uint256"}], "stateMutability": "view", "type": "function"},
    ]


def _approve_if_needed(w3, acct, token_addr: str, spender: str, amount: int) -> None:
    token = _contract(w3, token_addr, _erc20_abi())
    current = _call(lambda: token.functions.allowance(acct.address, spender).call())
    if amount > current:
        print(f"approve {token_addr} -> {spender} amount {amount}")
        _send(w3, acct, token.functions.approve(spender, amount))


def cmd_transfer(w3, acct, args) -> None:
    to = Web3.to_checksum_address(args.to)
    tx = {
        "from": acct.address,
        "to": to,
        "value": _wei(args.amount_tao),
        "gas": 21000,
        "gasPrice": _with_retry(lambda: w3.eth.gas_price),
        "nonce": _with_retry(lambda: w3.eth.get_transaction_count(acct.address)),
    }
    signed = w3.eth.account.sign_transaction(tx, acct.key)
    txhash = _with_retry(lambda: w3.eth.send_raw_transaction(signed.raw_transaction))
    receipt = _with_retry(lambda: w3.eth.wait_for_transaction_receipt(txhash, timeout=300))
    assert receipt.status == 1, f"transfer reverted: {txhash.hex()}"
    print(f"tx {txhash.hex()} sent {_wei(args.amount_tao)} wei to {to}")


def cmd_wrap(w3, acct, args) -> None:
    wtao = _contract(w3, _wtao_addr(args), _forge_abi("WrappedTAO"))
    _send(w3, acct, wtao.functions.deposit(), value=_wei(args.amount_tao))
    print("wrapped balance wei:", _call(lambda: wtao.functions.balanceOf(acct.address).call()))


def cmd_unwrap(w3, acct, args) -> None:
    wtao = _contract(w3, _wtao_addr(args), _forge_abi("WrappedTAO"))
    _send(w3, acct, wtao.functions.withdraw(_wei(args.amount_tao)))
    print("native balance wei:", _with_retry(lambda: w3.eth.get_balance(acct.address)))


def _dest_bytes32(args, prefix="dest") -> str:
    return _bytes32_arg(getattr(args, f"{prefix}_ss58", ""), getattr(args, f"{prefix}_hex", ""), prefix)


def cmd_bridge_all(w3, acct, args) -> None:
    pre = _pre_contract(w3, "balanceTransfer")
    dest = _dest_bytes32(args)
    _send(w3, acct, pre.functions.transferAll(dest, bool(args.keep_alive)))


def cmd_bridge_amount(w3, acct, args) -> None:
    pre = _pre_contract(w3, "balanceTransfer")
    dest = _dest_bytes32(args)
    _send(w3, acct, pre.functions.transferKeepAlive(dest, _rao_from_wei(_wei(args.amount_tao))))


def _vault(w3, args):
    addr = getattr(args, "vault", "") or _manifest_addr(TAO_MANIFEST, "taoStakingVault", "taostakingvault")
    if not addr:
        raise SystemExit("TaoStakingVault address unknown: run deploy_tao_contracts.py or pass --vault")
    return _contract(w3, addr, _forge_abi("TaoStakingVault"))


def cmd_stake(w3, acct, args) -> None:
    hotkey = _bytes32_arg(args.hotkey_ss58, args.hotkey_hex, "hotkey")
    wei = _wei(args.amount_tao)
    if args.via_vault:
        _send(w3, acct, _vault(w3, args).functions.stake(hotkey, int(args.netuid)), value=wei)
    else:
        pre = _pre_contract(w3, "stakingV2")
        _send(w3, acct, pre.functions.addStake(hotkey, _rao_from_wei(wei), int(args.netuid)), value=wei)
    print(f"staked {args.amount_tao} TAO to netuid {args.netuid} hotkey {hotkey}")


def cmd_unstake(w3, acct, args) -> None:
    # NOTE: removeStake amounts are ALPHA-denominated (1 alpha = 1e9 units),
    # not TAO rao — addStake takes TAO, remove/move take alpha (verified live
    # on testnet 945: 0.01 TAO bought ~865 alpha; rao-denominated unstake
    # reverts AmountTooLow). Use show-stake to read the alpha balance first.
    hotkey = _bytes32_arg(args.hotkey_ss58, args.hotkey_hex, "hotkey")
    alpha = int(Decimal(args.amount_alpha) * (10**9))
    if args.via_vault:
        _send(w3, acct, _vault(w3, args).functions.unstake(hotkey, int(args.netuid), alpha))
    else:
        pre = _pre_contract(w3, "stakingV2")
        _send(w3, acct, pre.functions.removeStake(hotkey, alpha, int(args.netuid)))


def cmd_move_stake(w3, acct, args) -> None:
    origin = _bytes32_arg(args.origin_hotkey_ss58, args.origin_hotkey_hex, "origin_hotkey")
    dest = _bytes32_arg(args.dest_hotkey_ss58, args.dest_hotkey_hex, "dest_hotkey")
    # moveStake amount is alpha-denominated (see cmd_unstake note).
    alpha = int(Decimal(args.amount_alpha) * (10**9))
    pre = _pre_contract(w3, "stakingV2")
    _send(
        w3, acct,
        pre.functions.moveStake(
            origin, dest, int(args.origin_netuid), int(args.dest_netuid), alpha,
        ),
    )


def cmd_show_stake(w3, acct, args) -> None:
    hotkey = _bytes32_arg(args.hotkey_ss58, args.hotkey_hex, "hotkey")
    coldkey = getattr(args, "coldkey_hex", "") or ""
    if coldkey:
        cold = "0x" + (coldkey[2:] if coldkey.startswith("0x") else coldkey).lower()
    else:
        mapping = _pre_contract(w3, "addressMapping")
        cold = _call(lambda: mapping.functions.addressMapping(acct.address).call())
        cold = "0x" + cold.hex() if isinstance(cold, (bytes, bytearray)) else str(cold)
    pre = _pre_contract(w3, "stakingV2")
    stake_rao = _call(lambda: pre.functions.getStake(hotkey, cold, int(args.netuid)).call())
    print(f"stake netuid={args.netuid} hotkey={hotkey} coldkey={cold} alpha_units={stake_rao} alpha={stake_rao / 1e9}")


def cmd_register_burn(w3, acct, args) -> None:
    hotkey = _bytes32_arg(args.hotkey_ss58, args.hotkey_hex, "hotkey")
    neuron = _pre_contract(w3, "neuron")
    _send(w3, acct, neuron.functions.burnedRegister(int(args.netuid), hotkey), value=_wei(args.amount_tao))


def cmd_register_subnet(w3, acct, args) -> None:
    hotkey = _bytes32_arg(args.hotkey_ss58, args.hotkey_hex, "hotkey")
    subnet = _pre_contract(w3, "subnet")
    _send(w3, acct, subnet.functions.registerNetwork(hotkey), value=_wei(args.amount_tao))


def cmd_set_weights(w3, acct, args) -> None:
    uids = [int(x) for x in args.uids.split(",") if x.strip() != ""]
    weights = [int(x) for x in args.weights.split(",") if x.strip() != ""]
    if len(uids) != len(weights):
        raise SystemExit("uids and weights length mismatch")
    neuron = _pre_contract(w3, "neuron")
    _send(w3, acct, neuron.functions.setWeights(int(args.netuid), uids, weights, int(args.version_key)))


def cmd_crowdloan(w3, acct, args) -> None:
    crowdloan = _pre_contract(w3, "crowdloan")
    wei = _wei(args.amount_tao)
    _send(w3, acct, crowdloan.functions.contribute(int(args.id), _rao_from_wei(wei)), value=wei)


def _deadline() -> int:
    return int(time.time()) + 600


def cmd_swap(w3, acct, args) -> None:
    router = _contract(w3, _router_addr(args), _router_abi())
    samu = _samu_addr(args)
    wtao = _wtao_addr(args)
    token_in = samu if args.token_in == "SAMU" else wtao
    token_out = wtao if args.token_in == "SAMU" else samu
    amount_in = _wei(args.amount)
    min_out = _wei(args.min_out) if args.min_out else 0
    _approve_if_needed(w3, acct, token_in, _router_addr(args), amount_in)
    _send(
        w3, acct,
        router.functions.swapExactTokensForTokens(
            amount_in, min_out, [token_in, token_out], acct.address, _deadline()
        ),
    )


def cmd_add_liquidity(w3, acct, args) -> None:
    router = _contract(w3, _router_addr(args), _router_abi())
    samu = _samu_addr(args)
    wtao_addr = _wtao_addr(args)
    samu_wei = _wei(args.samu_amount)
    tao_wei = _wei(args.tao)
    wtao = _contract(w3, wtao_addr, _forge_abi("WrappedTAO"))
    held = _call(lambda: wtao.functions.balanceOf(acct.address).call())
    if tao_wei > held:
        print(f"wrapping {tao_wei - held} wei for liquidity")
        _send(w3, acct, wtao.functions.deposit(), value=tao_wei - held)
    _approve_if_needed(w3, acct, samu, _router_addr(args), samu_wei)
    _approve_if_needed(w3, acct, wtao_addr, _router_addr(args), tao_wei)
    _send(
        w3, acct,
        router.functions.addLiquidity(
            samu, wtao_addr, samu_wei, tao_wei, 0, 0, acct.address, _deadline()
        ),
    )


def cmd_remove_liquidity(w3, acct, args) -> None:
    router = _contract(w3, _router_addr(args), _router_abi())
    samu = _samu_addr(args)
    wtao_addr = _wtao_addr(args)
    pair = DEX_MANIFEST.get("pair_samu_wtao", "")
    if not pair:
        raise SystemExit("pair address unknown: dex-manifest.json pair_samu_wtao missing")
    lp = _wei(args.lp)
    _approve_if_needed(w3, acct, pair, _router_addr(args), lp)
    _send(
        w3, acct,
        router.functions.removeLiquidity(
            samu, wtao_addr, lp, 0, 0, acct.address, _deadline()
        ),
    )


def _subs(w3, args):
    addr = getattr(args, "subscriptions", "") or _manifest_addr(
        TAO_MANIFEST, "taoSubscriptions", "taosubscriptions"
    )
    if not addr:
        raise SystemExit("TaoSubscriptions address unknown: run deploy_tao_contracts.py or pass --subscriptions")
    return _contract(w3, addr, _forge_abi("TaoSubscriptions"))


def cmd_sub_deposit(w3, acct, args) -> None:
    _send(w3, acct, _subs(w3, args).functions.subscribe(), value=_wei(args.amount_tao))


def cmd_sub_claim(w3, acct, args) -> None:
    _send(w3, acct, _subs(w3, args).functions.claimFor(Web3.to_checksum_address(args.subscriber)))


def cmd_sub_cancel(w3, acct, args) -> None:
    _send(w3, acct, _subs(w3, args).functions.cancel())


def cmd_airdrop_claim(w3, acct, args) -> None:
    addr = _manifest_addr(TAO_MANIFEST, "samuAirdrop", "samuairdrop")
    if not addr:
        raise SystemExit("SamuAirdrop not in tao manifest (deploy with TW_AIRDROP_ROOT set)")
    airdrop = _contract(w3, addr, _forge_abi("SamuAirdrop"))
    proof = []
    if args.proof:
        for part in args.proof.split(","):
            part = part.strip()
            if part:
                proof.append("0x" + (part[2:] if part.startswith("0x") else part).lower())
    _send(
        w3, acct,
        airdrop.functions.claim(
            Web3.to_checksum_address(args.account), _wei(args.amount), proof
        ),
    )


def cmd_vesting_release(w3, acct, args) -> None:
    addr = _manifest_addr(TAO_MANIFEST, "samuVesting", "samuvesting")
    if not addr:
        raise SystemExit("SamuVesting not in tao manifest (deploy with TW_VESTING_BENEFICIARY set)")
    vesting = _contract(w3, addr, _forge_abi("SamuVesting"))
    _send(w3, acct, vesting.functions.release())


def _add_hotkey(p, label="hotkey") -> None:
    p.add_argument(f"--{label}-ss58", default="")
    p.add_argument(f"--{label}-hex", default="")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("transfer"); p.add_argument("--to", required=True); p.add_argument("--amount-tao", required=True); p.set_defaults(fn=cmd_transfer)
    p = sub.add_parser("wrap"); p.add_argument("--amount-tao", required=True); p.add_argument("--wtao", default=""); p.set_defaults(fn=cmd_wrap)
    p = sub.add_parser("unwrap"); p.add_argument("--amount-tao", required=True); p.add_argument("--wtao", default=""); p.set_defaults(fn=cmd_unwrap)
    p = sub.add_parser("bridge-all"); _add_hotkey(p, "dest"); p.add_argument("--keep-alive", action="store_true"); p.set_defaults(fn=cmd_bridge_all)
    p = sub.add_parser("bridge-amount"); _add_hotkey(p, "dest"); p.add_argument("--amount-tao", required=True); p.set_defaults(fn=cmd_bridge_amount)
    p = sub.add_parser("stake"); _add_hotkey(p); p.add_argument("--netuid", required=True); p.add_argument("--amount-tao", required=True); p.add_argument("--via-vault", action="store_true"); p.add_argument("--vault", default=""); p.set_defaults(fn=cmd_stake)
    p = sub.add_parser("unstake"); _add_hotkey(p); p.add_argument("--netuid", required=True); p.add_argument("--amount-alpha", required=True); p.add_argument("--via-vault", action="store_true"); p.add_argument("--vault", default=""); p.set_defaults(fn=cmd_unstake)
    p = sub.add_parser("move-stake"); _add_hotkey(p, "origin-hotkey"); _add_hotkey(p, "dest-hotkey"); p.add_argument("--origin-netuid", required=True); p.add_argument("--dest-netuid", required=True); p.add_argument("--amount-alpha", required=True); p.set_defaults(fn=cmd_move_stake)
    p = sub.add_parser("show-stake"); _add_hotkey(p); p.add_argument("--netuid", required=True); p.add_argument("--coldkey-hex", default=""); p.set_defaults(fn=cmd_show_stake)
    p = sub.add_parser("register-burn"); _add_hotkey(p); p.add_argument("--netuid", required=True); p.add_argument("--amount-tao", required=True); p.set_defaults(fn=cmd_register_burn)
    p = sub.add_parser("register-subnet"); _add_hotkey(p); p.add_argument("--amount-tao", required=True); p.set_defaults(fn=cmd_register_subnet)
    p = sub.add_parser("set-weights"); p.add_argument("--netuid", required=True); p.add_argument("--uids", required=True); p.add_argument("--weights", required=True); p.add_argument("--version-key", default="1"); p.set_defaults(fn=cmd_set_weights)
    p = sub.add_parser("crowdloan"); p.add_argument("--id", required=True); p.add_argument("--amount-tao", required=True); p.set_defaults(fn=cmd_crowdloan)
    p = sub.add_parser("swap"); p.add_argument("--token-in", choices=["SAMU", "WTAO"], required=True); p.add_argument("--amount", required=True); p.add_argument("--min-out", default="0"); p.add_argument("--router", default=""); p.add_argument("--samu", default=""); p.add_argument("--wtao", default=""); p.set_defaults(fn=cmd_swap)
    p = sub.add_parser("add-liquidity"); p.add_argument("--samu-amount", required=True); p.add_argument("--tao", required=True); p.add_argument("--router", default=""); p.add_argument("--samu", default=""); p.add_argument("--wtao", default=""); p.set_defaults(fn=cmd_add_liquidity)
    p = sub.add_parser("remove-liquidity"); p.add_argument("--lp", required=True); p.add_argument("--router", default=""); p.add_argument("--samu", default=""); p.add_argument("--wtao", default=""); p.set_defaults(fn=cmd_remove_liquidity)
    p = sub.add_parser("sub-deposit"); p.add_argument("--amount-tao", required=True); p.add_argument("--subscriptions", default=""); p.set_defaults(fn=cmd_sub_deposit)
    p = sub.add_parser("sub-claim"); p.add_argument("--subscriber", required=True); p.add_argument("--subscriptions", default=""); p.set_defaults(fn=cmd_sub_claim)
    p = sub.add_parser("sub-cancel"); p.add_argument("--subscriptions", default=""); p.set_defaults(fn=cmd_sub_cancel)
    p = sub.add_parser("airdrop-claim"); p.add_argument("--account", required=True); p.add_argument("--amount", required=True); p.add_argument("--proof", default=""); p.set_defaults(fn=cmd_airdrop_claim)
    p = sub.add_parser("vesting-release"); p.set_defaults(fn=cmd_vesting_release)

    args = ap.parse_args()
    w3 = Web3(Web3.HTTPProvider(RPC))
    _assert_chain(w3)
    acct = _load_account()
    print(f"signer {acct.address} chain {EXPECTED_CHAIN_ID}")
    args.fn(w3, acct, args)


if __name__ == "__main__":
    main()
