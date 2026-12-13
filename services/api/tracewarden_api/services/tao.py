"""TAO EVM contract reads + unsigned transaction building (no key custody).

Reads go over plain JSON-RPC (httpx, already an API dependency); the API
never holds a signing key: `build_tx` returns unsigned transactions for a
browser wallet to sign and broadcast. ABI encoding is implemented locally
(pure-python Keccak-256) so the API image needs no web3 dependency — the
same lazy-dependency stance as services/gamma.py.

Denominations: EVM value is wei (1 TAO = 1e18); substrate amounts are rao
(1 TAO = 1e9); staking-v2 addStake takes rao + value, while
removeStake/moveStake/getStake are alpha-denominated (1 alpha = 1e9 units).
"""

from __future__ import annotations

import time
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

import httpx

from tracewarden_api.problems import ProblemError
from tracewarden_api.tao_registry import REGISTRY

_MASK64 = (1 << 64) - 1
_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A,
    0x8000000080008000, 0x000000000000808B, 0x0000000080000001,
    0x8000000080008081, 0x8000000000008009, 0x000000000000008A,
    0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
    0x8000000000008003, 0x8000000000008002, 0x8000000000000080,
    0x000000000000800A, 0x800000008000000A, 0x8000000080008081,
    0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_RHO = [
    [0, 36, 3, 41, 18],
    [1, 44, 10, 45, 2],
    [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56],
    [27, 20, 39, 8, 14],
]


def _rot(v: int, n: int) -> int:
    if n == 0:
        return v & _MASK64
    return ((v << n) | (v >> (64 - n))) & _MASK64


def _keccak_f1600(a: list[int]) -> None:
    for rnd in range(24):
        c = [a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rot(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                a[x + 5 * y] ^= d[x]
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                b[y + 5 * ((2 * x + 3 * y) % 5)] = _rot(a[x + 5 * y], _RHO[x][y])
        for x in range(5):
            for y in range(5):
                a[x + 5 * y] = b[x + 5 * y] ^ ((~b[(x + 1) % 5 + 5 * y]) & b[(x + 2) % 5 + 5 * y])
        a[0] ^= _RC[rnd]


def keccak256(data: bytes) -> bytes:
    """Keccak-256 (Ethereum flavour, delimited suffix 01, rate 1088)."""
    rate = 136
    state = [0] * 25
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != rate - 1:
        padded.append(0x00)
    padded.append(0x80)
    for off in range(0, len(padded), rate):
        block = padded[off : off + rate]
        for i in range(rate // 8):
            state[i] ^= int.from_bytes(block[i * 8 : i * 8 + 8], "little")
        _keccak_f1600(state)
    out = bytearray()
    while 32 > len(out):
        for i in range(rate // 8):
            out += state[i].to_bytes(8, "little")
            if len(out) >= 32:
                break
        if 32 > len(out):
            _keccak_f1600(state)
    return bytes(out[:32])


def _word(v: int) -> bytes:
    return int(v).to_bytes(32, "big")


def _is_dynamic(t: str) -> bool:
    return t in ("string", "bytes") or t.endswith("[]")


def _enc_static(t: str, v: Any) -> bytes:
    if t == "address":
        return _word(int(str(v), 16))
    if t == "bool":
        return _word(1 if v else 0)
    if t == "bytes32":
        raw = bytes.fromhex(str(v)[2:] if str(v).startswith("0x") else str(v))
        if len(raw) > 32:
            raise ProblemError(400, "tao-invalid-param", "bytes32 value too long")
        return raw + b"\x00" * (32 - len(raw))
    if t.startswith("uint"):
        iv = int(v)
        if 0 > iv:
            raise ProblemError(400, "tao-invalid-param", f"negative value for {t}")
        return _word(iv)
    raise ProblemError(400, "tao-invalid-param", f"unsupported ABI type {t}")


def _enc_dynamic(t: str, v: Any) -> bytes:
    if t == "string":
        raw = str(v).encode()
        pad = (32 - len(raw) % 32) % 32
        return _word(len(raw)) + raw + b"\x00" * pad
    if t == "bytes":
        raw = bytes.fromhex(str(v)[2:] if str(v).startswith("0x") else str(v))
        pad = (32 - len(raw) % 32) % 32
        return _word(len(raw)) + raw + b"\x00" * pad
    if t.endswith("[]"):
        elem = t[:-2]
        items = [_enc_static(elem, x) for x in v]
        return _word(len(items)) + b"".join(items)
    raise ProblemError(400, "tao-invalid-param", f"unsupported ABI type {t}")


def encode_args(types: list[str], values: list[Any]) -> bytes:
    if len(types) != len(values):
        raise ProblemError(400, "tao-invalid-param", "argument count mismatch")
    heads: list[bytes] = []
    tails: list[bytes] = []
    head_size = 32 * len(types)
    offset = head_size
    for t, v in zip(types, values):
        if _is_dynamic(t):
            tail = _enc_dynamic(t, v)
            heads.append(_word(offset))
            tails.append(tail)
            offset += len(tail)
        else:
            heads.append(_enc_static(t, v))
    return b"".join(heads) + b"".join(tails)


def encode_call(name: str, types: list[str], values: list[Any]) -> str:
    sig = f"{name}({','.join(types)})"
    selector = keccak256(sig.encode())[:4]
    return "0x" + (selector + encode_args(types, values)).hex()


def _pre(index: int) -> str:
    return "0x%040x" % index


PRE_STAKING_V2 = _pre(2053)
PRE_BALANCE_TRANSFER = _pre(2048)
PRE_SUBNET = _pre(2051)
PRE_NEURON = _pre(2052)
PRE_CROWDLOAN = _pre(2057)
PRE_ADDRESS_MAPPING = _pre(2060)

WEI_PER_TAO = 10**18
RAO_PER_TAO = 10**9
ALPHA_UNITS = 10**9


def _bad(detail: str) -> ProblemError:
    return ProblemError(400, "tao-invalid-param", "Invalid TAO transaction parameters", detail=detail)


def _units(value: Any, field: str, per_unit: int = WEI_PER_TAO, allow_zero: bool = False) -> int:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise _bad(f"{field} must be a decimal number")
    scaled = dec * per_unit
    if scaled != scaled.to_integral_value():
        raise _bad(f"{field} has more precision than the chain unit allows")
    ivalue = int(scaled)
    if 0 > ivalue or (ivalue == 0 and not allow_zero):
        raise _bad(f"{field} must be positive")
    return ivalue


def _address(value: Any, field: str) -> str:
    s = str(value or "")
    if len(s) != 42 or not s.startswith("0x"):
        raise _bad(f"{field} must be a 0x-prefixed 20-byte address")
    try:
        int(s[2:], 16)
    except ValueError:
        raise _bad(f"{field} must be hex")
    if any(c not in "0123456789abcdefABCDEF" for c in s[2:]):
        raise _bad(f"{field} must be hex")
    return s


def _bytes32(value: Any, field: str) -> str:
    s = str(value or "")
    h = s[2:] if s.startswith("0x") else s
    if len(h) != 64:
        raise _bad(f"{field} must be 32 bytes (64 hex chars)")
    try:
        int(h, 16)
    except ValueError:
        raise _bad(f"{field} must be hex")
    return "0x" + h.lower()


def _int_param(value: Any, field: str, lo: int, hi: int) -> int:
    try:
        iv = int(value)
    except (TypeError, ValueError):
        raise _bad(f"{field} must be an integer")
    if lo > iv or iv > hi:
        raise _bad(f"{field} out of range [{lo}, {hi}]")
    return iv


def _contract(chain_id: int, key: str) -> str:
    entry = REGISTRY.get(chain_id, {})
    for c in entry.get("contracts", []):
        if c["key"] == key:
            return c["address"]
    raise _bad(f"contract {key} is not deployed on chain {chain_id} yet")


def _find_contract(chain_id: int, key: str) -> str | None:
    entry = REGISTRY.get(chain_id, {})
    for c in entry.get("contracts", []):
        if c["key"] == key:
            return c["address"]
    return None


class TaoReader(Protocol):
    """Read-side TAO chain queries (mirrors services/gamma.py protocol style)."""

    def balances(
        self, address: str, chain_id: int, netuid: int, hotkey_hex: str | None = None
    ) -> dict[str, Any]:
        ...

    def estimate_gas(self, chain_id: int, tx: dict[str, Any]) -> int | None:
        ...


class RpcTaoReader:
    """JSON-RPC reader over httpx. No signing key is involved anywhere."""

    def __init__(self, rpc_urls: dict[int, str]) -> None:
        self._rpc_urls = {k: v for k, v in rpc_urls.items() if v}

    def _url(self, chain_id: int) -> str:
        url = self._rpc_urls.get(chain_id, "")
        if not url:
            raise ProblemError(
                503, "tao-rpc-unavailable", "TAO RPC unavailable",
                detail=f"no RPC configured for chain {chain_id}",
            )
        return url

    def _rpc(self, chain_id: int, method: str, params: list[Any]) -> Any:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    self._url(chain_id),
                    json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                    headers={"Content-Type": "application/json"},
                )
                resp.raise_for_status()
                payload = resp.json()
        except ProblemError:
            raise
        except Exception as exc:  # noqa: BLE001 — chain/transport errors surface as 503
            raise ProblemError(
                503, "tao-rpc-unavailable", "TAO RPC unavailable", detail=str(exc)[:300]
            ) from exc
        if "error" in payload:
            raise ProblemError(
                503, "tao-rpc-unavailable", "TAO RPC unavailable",
                detail=str(payload["error"])[:300],
            )
        return payload.get("result")

    def _call_uint(self, chain_id: int, to: str, data: str) -> int | None:
        try:
            result = self._rpc(chain_id, "eth_call", [{"to": to, "data": data}, "latest"])
            if result in (None, "0x", "0x0"):
                return None
            return int(result, 16)
        except ProblemError:
            raise
        except Exception:  # noqa: BLE001 — a missing optional read degrades to null
            return None

    def _call_bytes32(self, chain_id: int, to: str, data: str) -> str | None:
        try:
            result = self._rpc(chain_id, "eth_call", [{"to": to, "data": data}, "latest"])
            if not result or len(result) < 66:
                return None
            return "0x" + result[-64:].lower()
        except ProblemError:
            raise
        except Exception:  # noqa: BLE001
            return None

    def estimate_gas(self, chain_id: int, tx: dict[str, Any]) -> int | None:
        try:
            result = self._rpc(chain_id, "eth_estimateGas", [tx])
            return int(result, 16) if result else None
        except Exception:  # noqa: BLE001 — gas is advisory; wallets re-estimate
            return None

    def balances(
        self, address: str, chain_id: int, netuid: int, hotkey_hex: str | None = None
    ) -> dict[str, Any]:
        address = _address(address, "address")
        native = self._rpc(chain_id, "eth_getBalance", [address, "latest"])
        native_wei = int(native, 16) if native else 0
        out: dict[str, Any] = {
            "address": address,
            "chain_id": chain_id,
            "native_wei": str(native_wei),
            "native_tao": str(Decimal(native_wei) / Decimal(WEI_PER_TAO)),
            "wrapped_tao_wei": None,
            "samu_wei": None,
            "mirror_coldkey_hex": None,
            "stake_alpha_units": None,
            "stake_netuid": netuid if hotkey_hex else None,
        }
        wtao = _find_contract(chain_id, "wrappedTao")
        if wtao:
            bal = self._call_uint(chain_id, wtao, encode_call("balanceOf", ["address"], [address]))
            out["wrapped_tao_wei"] = str(bal) if bal is not None else None
        samu = _find_contract(chain_id, "samu")
        if samu:
            bal = self._call_uint(chain_id, samu, encode_call("balanceOf", ["address"], [address]))
            out["samu_wei"] = str(bal) if bal is not None else None
        mirror = self._call_bytes32(
            chain_id, PRE_ADDRESS_MAPPING,
            encode_call("addressMapping", ["address"], [address]),
        )
        out["mirror_coldkey_hex"] = mirror
        if hotkey_hex and mirror:
            stake = self._call_uint(
                chain_id, PRE_STAKING_V2,
                encode_call("getStake", ["bytes32", "bytes32", "uint256"],
                            [_bytes32(hotkey_hex, "hotkey_hex"), mirror, netuid]),
            )
            out["stake_alpha_units"] = str(stake) if stake is not None else None
            if stake is not None:
                out["stake_alpha"] = str(Decimal(stake) / Decimal(ALPHA_UNITS))
        return out


def _tx(label: str, to: str, value: int, data: str, chain_id: int, reader: TaoReader | None, from_address: str | None) -> dict[str, Any]:
    tx: dict[str, Any] = {
        "label": label,
        "to": to,
        "value_wei": str(value),
        "data": data,
        "gas_estimate": None,
    }
    if reader is not None and from_address:
        est = reader.estimate_gas(
            chain_id,
            {"from": from_address, "to": to, "value": hex(value), "data": data},
        )
        if est is not None:
            tx["gas_estimate"] = str(int(est * 1.25) + 21000)
    return tx


def _deadline(params: dict[str, Any]) -> int:
    raw = params.get("deadline")
    if raw is not None:
        try:
            return int(raw)
        except (TypeError, ValueError):
            raise _bad("deadline must be a unix timestamp integer")
    return int(time.time()) + 600


def build_tx(
    action: str,
    chain_id: int,
    params: dict[str, Any],
    reader: TaoReader | None = None,
    from_address: str | None = None,
) -> dict[str, Any]:
    """Build unsigned transaction(s) for an action. Wallets sign+broadcast."""
    if from_address:
        from_address = _address(from_address, "from_address")
    txs: list[dict[str, Any]] = []

    def add(label: str, to: str, value: int, data: str) -> None:
        txs.append(_tx(label, to, value, data, chain_id, reader, from_address))

    if action == "transfer":
        to = _address(params.get("to"), "to")
        wei = _units(params.get("amount_tao"), "amount_tao")
        add("native transfer", to, wei, "0x")

    elif action == "wrap":
        wtao = _contract(chain_id, "wrappedTao")
        wei = _units(params.get("amount_tao"), "amount_tao")
        add("wrap TAO (deposit)", wtao, wei, encode_call("deposit", [], []))

    elif action == "unwrap":
        wtao = _contract(chain_id, "wrappedTao")
        wei = _units(params.get("amount_tao"), "amount_tao")
        add("unwrap WTAO (withdraw)", wtao, 0, encode_call("withdraw", ["uint256"], [wei]))

    elif action == "bridge_amount":
        dest = _bytes32(params.get("dest_account_hex"), "dest_account_hex")
        rao = _units(params.get("amount_tao"), "amount_tao", per_unit=RAO_PER_TAO)
        data = encode_call("transferKeepAlive", ["bytes32", "uint256"], [dest, rao])
        add("bridge EVM->ss58 (transferKeepAlive, from signer balance)", PRE_BALANCE_TRANSFER, 0, data)

    elif action == "bridge_all":
        dest = _bytes32(params.get("dest_account_hex"), "dest_account_hex")
        keep_alive = bool(params.get("keep_alive", False))
        data = encode_call("transferAll", ["bytes32", "bool"], [dest, keep_alive])
        add("bridge EVM->ss58 (transferAll, from signer balance)", PRE_BALANCE_TRANSFER, 0, data)

    elif action == "stake":
        hotkey = _bytes32(params.get("hotkey_hex"), "hotkey_hex")
        netuid = _int_param(params.get("netuid"), "netuid", 0, 2**32 - 1)
        wei = _units(params.get("amount_tao"), "amount_tao")
        rao = wei // RAO_PER_TAO
        if rao == 0:
            raise _bad("amount_tao below 1 rao")
        data = encode_call("addStake", ["bytes32", "uint256", "uint256"], [hotkey, rao, netuid])
        add("stake (addStake, TAO rao + value)", PRE_STAKING_V2, wei, data)

    elif action == "unstake":
        hotkey = _bytes32(params.get("hotkey_hex"), "hotkey_hex")
        netuid = _int_param(params.get("netuid"), "netuid", 0, 2**32 - 1)
        alpha = _units(params.get("amount_alpha"), "amount_alpha", per_unit=ALPHA_UNITS)
        data = encode_call("removeStake", ["bytes32", "uint256", "uint256"], [hotkey, alpha, netuid])
        add("unstake (removeStake, alpha amount)", PRE_STAKING_V2, 0, data)

    elif action == "register_burn":
        hotkey = _bytes32(params.get("hotkey_hex"), "hotkey_hex")
        netuid = _int_param(params.get("netuid"), "netuid", 0, 65535)
        wei = _units(params.get("amount_tao"), "amount_tao")
        data = encode_call("burnedRegister", ["uint16", "bytes32"], [netuid, hotkey])
        add("burned register (burn cost in value)", PRE_NEURON, wei, data)

    elif action == "register_subnet":
        hotkey = _bytes32(params.get("hotkey_hex"), "hotkey_hex")
        wei = _units(params.get("amount_tao"), "amount_tao")
        data = encode_call("registerNetwork", ["bytes32"], [hotkey])
        add("register subnet (dynamic lock in value)", PRE_SUBNET, wei, data)

    elif action == "set_weights":
        netuid = _int_param(params.get("netuid"), "netuid", 0, 65535)
        uids = params.get("uids")
        weights = params.get("weights")
        if not isinstance(uids, list) or not isinstance(weights, list) or len(uids) != len(weights) or not uids:
            raise _bad("uids and weights must be non-empty equal-length lists")
        version_key = _int_param(params.get("version_key", 1), "version_key", 0, 2**64 - 1)
        data = encode_call(
            "setWeights", ["uint16", "uint16[]", "uint16[]", "uint64"],
            [netuid, uids, weights, version_key],
        )
        add("set weights", PRE_NEURON, 0, data)

    elif action == "crowdloan_contribute":
        cid = _int_param(params.get("id"), "id", 0, 4294967295)
        wei = _units(params.get("amount_tao"), "amount_tao")
        rao = wei // RAO_PER_TAO
        if rao == 0:
            raise _bad("amount_tao below 1 rao")
        data = encode_call("contribute", ["uint32", "uint64"], [cid, rao])
        add("crowdloan contribute", PRE_CROWDLOAN, wei, data)

    elif action == "swap":
        router = _contract(chain_id, "router")
        samu = _contract(chain_id, "samu")
        wtao = _contract(chain_id, "wrappedTao")
        token_in_name = str(params.get("token_in", "")).upper()
        if token_in_name not in ("SAMU", "WTAO"):
            raise _bad("token_in must be SAMU or WTAO")
        token_in = samu if token_in_name == "SAMU" else wtao
        token_out = wtao if token_in_name == "SAMU" else samu
        amount_in = _units(params.get("amount"), "amount")
        min_out = _units(params.get("min_out", "0"), "min_out", allow_zero=True)
        if not from_address:
            raise _bad("from_address is required for swap (approve + swap use the signer)")
        add(
            f"approve {token_in_name} to router", token_in, 0,
            encode_call("approve", ["address", "uint256"], [router, amount_in]),
        )
        add(
            "swapExactTokensForTokens", router, 0,
            encode_call(
                "swapExactTokensForTokens",
                ["uint256", "uint256", "address[]", "address", "uint256"],
                [amount_in, min_out, [token_in, token_out], from_address, _deadline(params)],
            ),
        )

    elif action == "add_liquidity":
        router = _contract(chain_id, "router")
        samu = _contract(chain_id, "samu")
        wtao = _contract(chain_id, "wrappedTao")
        if not from_address:
            raise _bad("from_address is required for add_liquidity")
        samu_wei = _units(params.get("samu_amount"), "samu_amount")
        tao_wei = _units(params.get("tao_amount"), "tao_amount")
        wrap_wei = tao_wei
        if reader is not None:
            try:
                held = reader.balances(from_address, chain_id, 0, None).get("wrapped_tao_wei")
                if held is not None:
                    shortfall = tao_wei - int(held)
                    wrap_wei = shortfall if shortfall > 0 else 0
            except Exception:  # noqa: BLE001 — fall back to wrapping the full amount
                wrap_wei = tao_wei
        if wrap_wei > 0:
            add("wrap TAO for liquidity", wtao, wrap_wei, encode_call("deposit", [], []))
        add("approve SAMU to router", samu, 0, encode_call("approve", ["address", "uint256"], [router, samu_wei]))
        add("approve WTAO to router", wtao, 0, encode_call("approve", ["address", "uint256"], [router, tao_wei]))
        add(
            "addLiquidity", router, 0,
            encode_call(
                "addLiquidity",
                ["address", "address", "uint256", "uint256", "uint256", "uint256", "address", "uint256"],
                [samu, wtao, samu_wei, tao_wei, 0, 0, from_address, _deadline(params)],
            ),
        )

    elif action == "remove_liquidity":
        router = _contract(chain_id, "router")
        samu = _contract(chain_id, "samu")
        wtao = _contract(chain_id, "wrappedTao")
        pair = _contract(chain_id, "pair_samu_wtao")
        if not from_address:
            raise _bad("from_address is required for remove_liquidity")
        lp = _units(params.get("lp_amount"), "lp_amount")
        add("approve LP to router", pair, 0, encode_call("approve", ["address", "uint256"], [router, lp]))
        add(
            "removeLiquidity", router, 0,
            encode_call(
                "removeLiquidity",
                ["address", "address", "uint256", "uint256", "uint256", "address", "uint256"],
                [samu, wtao, lp, 0, 0, from_address, _deadline(params)],
            ),
        )

    elif action == "sub_deposit":
        subs = _contract(chain_id, "taoSubscriptions")
        wei = _units(params.get("amount_tao"), "amount_tao")
        add("subscription deposit", subs, wei, encode_call("subscribe", [], []))

    elif action == "sub_claim":
        subs = _contract(chain_id, "taoSubscriptions")
        subscriber = _address(params.get("subscriber"), "subscriber")
        add("subscription claim (merchant)", subs, 0, encode_call("claimFor", ["address"], [subscriber]))

    elif action == "sub_cancel":
        subs = _contract(chain_id, "taoSubscriptions")
        add("subscription cancel", subs, 0, encode_call("cancel", [], []))

    else:
        raise _bad(f"unknown action {action!r}")

    return {"action": action, "chain_id": chain_id, "from_address": from_address, "transactions": txs}
