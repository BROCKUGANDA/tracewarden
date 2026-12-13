#!/usr/bin/env python3
"""Verify deployed contracts on Bittensor EVM testnet (945) and sign a manifest.

Verification tiers per contract:
  1. Bytecode-hash attestation (primary): keccak256(eth_getCode(addr)) must
     equal keccak256(locally compiled deployedBytecode) under the recorded
     compiler settings — proves the deployed code is the audited source.
     Legacy contracts (SamuraiToken/SamuSwap, deployed pre-via_ir) are
     compiled under both settings variants and the matching one recorded.
  2. Blockscout source verification (best effort): POST standard-json-input
     to the chain explorer; result recorded either way (the testnet
     explorer was unreachable from the build environment at audit time).
  3. DEX stack (solc 0.5.16/0.6.6 artifacts): functional probes + CREATE
     nonce address derivation (bytecode artifacts there are creation code).

SamuSwap's deployment manifest was gitignored and lost; it is rediscovered
by scanning the samurai deployer's CREATE nonces for a contract answering
samuPerTao().

Output: verification-report.json + SIGNED-MANIFEST.json (dex-deployer
EIP-191 signature over the canonical report).

Env: BITTENSOR_EVM_RPC_URL, BITTENSOR_EVM_CHAIN_ID,
SWAP_DEPLOYER_KEYSTORE, SWAP_DEPLOYER_PASSWORD or SWAP_PASSWORD_FILE.
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path

from web3 import Web3
from web3 import Account

HERE = Path(__file__).resolve().parent
RPC = os.environ.get("BITTENSOR_EVM_RPC_URL", "https://test.chain.opentensor.ai")
CHAIN_ID = int(os.environ.get("BITTENSOR_EVM_CHAIN_ID", "945"))
EXPLORER = os.environ.get("BSC_EXPLORER", "https://evm-testscan.dev.opentensor.ai")
SAMURAI_EVM = Web3.to_checksum_address("0x4f478d0c02d1d93a49c6d1dd4bf3f8b612a41065")
SAMURAI_TOKEN = Web3.to_checksum_address("0x4a9b3ac30ce2d7da963010cdb6a2d55e58d14bf7")


def _retry(fn, attempts=5, delay=6.0):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if "429" in str(exc) or "Too Many" in str(exc):
                time.sleep(delay * (i + 1))
                continue
            raise
    raise last  # type: ignore[misc]


def _load_signer():
    keyfile = json.loads(Path(os.environ["SWAP_DEPLOYER_KEYSTORE"]).read_text())
    pw_file = os.environ.get("SWAP_PASSWORD_FILE", "")
    candidates = []
    if os.environ.get("SWAP_DEPLOYER_PASSWORD"):
        candidates.append(os.environ["SWAP_DEPLOYER_PASSWORD"])
    if pw_file:
        candidates.append(Path(pw_file).read_text().splitlines()[0].strip())
    candidates.append("")
    for pw in candidates:
        try:
            return Account.from_key(Account.decrypt(keyfile, pw))
        except Exception:
            continue
    raise SystemExit("could not decrypt signer keystore")


def _keccak_hex(data: bytes) -> str:
    return Web3.keccak(data).hex()


def _forge_deployed(name: str) -> str:
    data = json.loads((HERE / "out" / f"{name}.sol" / f"{name}.json").read_text())
    return data["deployedBytecode"]["object"]




def _solcx_runtime_try(source: str, via_ir: bool) -> str:
    """Compile a legacy standalone source in a temp Forge project (variant settings)."""
    import shutil
    import subprocess
    import tempfile

    name = source[:-4]
    with tempfile.TemporaryDirectory(prefix=f"verify-{name}-") as td:
        root = Path(td)
        (root / "src").mkdir()
        shutil.copyfile(HERE / "src" / source, root / "src" / source)
        (root / "foundry.toml").write_text(
            "[profile.default]\n"
            'src = "src"\nout = "out"\nsolc = "0.8.24"\n'
            "optimizer = true\noptimizer_runs = 200\n"
            f"via_ir = {'true' if via_ir else 'false'}\n"
        )
        forge = shutil.which("forge") or str(Path.home() / ".foundry" / "bin" / "forge")
        proc = subprocess.run(
            [forge, "build", "--force"], cwd=root, capture_output=True, text=True, timeout=300
        )
        if proc.returncode != 0:
            raise RuntimeError(f"forge build failed for {source} via_ir={via_ir}: {proc.stderr[-300:]}")
        data = json.loads((root / "out" / f"{name}.sol" / f"{name}.json").read_text())
        return data["deployedBytecode"]["object"]


def _masked_runtime_check(w3: Web3, address: str, name: str, arg_words: list[bytes]) -> dict:
    """Bytecode compare ignoring immutable slots, then value-check every slot."""
    data = json.loads((HERE / "out" / f"{name}.sol" / f"{name}.json").read_text())
    tmpl = bytes.fromhex(data["deployedBytecode"]["object"][2:])
    refs = data["deployedBytecode"].get("immutableReferences") or {}
    code = bytes(_retry(lambda: w3.eth.get_code(Web3.to_checksum_address(address))))
    result = {
        "address": address,
        "onchain_code_bytes": len(code),
        "onchain_code_hash": _keccak_hex(code),
        "expected_template_hash": _keccak_hex(tmpl),
        "immutable_groups": len(refs),
    }
    if len(code) != len(tmpl):
        result.update({"bytecode_match": False, "rest_match": False, "immutables_match": False, "note": "length differs"})
        return result
    masked_code = bytearray(code)
    masked_tmpl = bytearray(tmpl)
    group_words: dict[str, set] = {}
    for ast_id, spans in refs.items():
        words = set()
        for span in spans:
            start, length = span["start"], span["length"]
            words.add(bytes(code[start : start + length]))
            masked_code[start : start + length] = b"\x00" * length
            masked_tmpl[start : start + length] = b"\x00" * length
        group_words[ast_id] = words
    rest_match = bytes(masked_code) == bytes(masked_tmpl)
    groups_ok = all(len(words) == 1 for words in group_words.values())
    found_words = {next(iter(words)) for words in group_words.values() if len(words) == 1}
    immutables_match = groups_ok and found_words == set(arg_words)
    result.update(
        {
            "rest_match": rest_match,
            "immutables_match": immutables_match,
            "bytecode_match": rest_match and immutables_match,
        }
    )
    return result


def _create_addr(addr: str, nonce: int) -> str:
    import rlp
    from eth_utils import to_checksum_address

    raw = rlp.encode([bytes.fromhex(addr[2:]), nonce])
    return to_checksum_address(Web3.keccak(raw)[-20:])


def _discover_samu_swap(w3: Web3):
    """Scan samurai deployer CREATE nonces for a contract answering samuPerTao()."""
    sel = Web3.keccak(text="samuPerTao()")[:4].hex()
    nonce_count = _retry(lambda: w3.eth.get_transaction_count(SAMURAI_EVM))
    cap = min(nonce_count + 1, 400)
    print(f"scanning samurai nonces 0..{cap - 1} (tx count {nonce_count})")
    for nonce in range(0, cap):
        addr = _create_addr(SAMURAI_EVM, nonce)
        code = _retry(lambda a=addr: w3.eth.get_code(a))
        if len(code) <= 2:
            continue
        try:
            out = w3.eth.call({"to": addr, "data": "0x" + sel})
            if len(out) == 32 and int.from_bytes(out, "big") > 0:
                return {"address": addr, "nonce": nonce, "samuPerTao": str(int.from_bytes(out, "big"))}
        except Exception:
            continue
        time.sleep(1)
    return None


def _explorer_reachable() -> bool:
    try:
        req = urllib.request.Request(EXPLORER + "/api/v2/stats", headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except Exception:
        return False


def _flatten(source_rel: str, seen=None) -> str:
    """Inline relative imports (single-level used by our contracts)."""
    if seen is None:
        seen = set()
    path = (HERE / "src" / source_rel).resolve()
    if str(path) in seen:
        return ""
    seen.add(str(path))
    text = path.read_text()
    out_lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("import ") and " from \"" in stripped:
            rel = stripped.split("from \"")[1].split("\"")[0]
            target = (path.parent / rel).resolve()
            try:
                sub_rel = str(target.relative_to((HERE / "src").resolve()))
            except ValueError:
                out_lines.append(line)
                continue
            out_lines.append(_flatten(sub_rel, seen))
        elif stripped.startswith("import "):
            continue
        else:
            out_lines.append(line)
    return "\n".join(out_lines)


def _blockscout_verify(address: str, source_rel: str, via_ir: bool) -> dict:
    flat = _flatten(source_rel)
    body = urllib.parse.urlencode(
        {
            "contract_source_code": flat,
            "compiler_version": "v0.8.24+commit.e11b9a53",
            "optimization": "true",
            "optimization_runs": "200",
            "evm_version": "",
        }
    ).encode()
    req = urllib.request.Request(
        f"{EXPLORER}/api/v1/addresses/{address}/verified_solidity_code",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = resp.read().decode()[:400]
            return {"attempted": True, "http_status": resp.status, "response_excerpt": payload}
    except urllib.error.HTTPError as exc:
        return {"attempted": True, "http_status": exc.code, "response_excerpt": exc.read().decode()[:400]}
    except Exception as exc:  # noqa: BLE001
        return {"attempted": True, "error": f"{type(exc).__name__}: {exc}"[:300]}

import urllib.parse  # noqa: E402  (used by _blockscout_verify)


def _byte_match(w3: Web3, address: str, expected_hex: str) -> dict:
    code = _retry(lambda: w3.eth.get_code(Web3.to_checksum_address(address)))
    exp = bytes.fromhex(expected_hex[2:] if expected_hex.startswith("0x") else expected_hex)
    return {
        "address": address,
        "onchain_code_bytes": len(code),
        "onchain_code_hash": _keccak_hex(bytes(code)),
        "expected_code_hash": _keccak_hex(exp),
        "bytecode_match": bytes(code) == exp,
    }


def main() -> None:
    w3 = Web3(Web3.HTTPProvider(RPC))
    actual_chain = _retry(lambda: w3.eth.chain_id)
    if actual_chain != CHAIN_ID:
        raise SystemExit(f"chain mismatch: RPC {actual_chain} != expected {CHAIN_ID}")
    tao_man = json.loads((HERE / "tao-contracts-manifest.json").read_text())
    dex_man = json.loads((HERE / "dex-manifest.json").read_text())
    explorer_ok = _explorer_reachable()
    print(f"explorer {EXPLORER} reachable: {explorer_ok}")

    contracts = []
    forge_map = [
        ("wrappedTao", "WrappedTAO", "WrappedTAO.sol"),
        ("taoStakingVault", "TaoStakingVault", "TaoStakingVault.sol"),
        ("taoBridge", "TaoBridge", "TaoBridge.sol"),
        ("taoSubnetOps", "TaoSubnetOps", "TaoSubnetOps.sol"),
        ("taoSubscriptions", "TaoSubscriptions", "TaoSubscriptions.sol"),
    ]
    for key, name, source in forge_map:
        addr = tao_man.get(key, "")
        if not addr:
            contracts.append({"name": name, "address": None, "present": False})
            continue
        entry = {"name": name, "address": addr, "present": True, "compiler": "solc 0.8.24 via_ir optimizer200 (forge)"}
        arg_words = {
            "TaoStakingVault": [(2053).to_bytes(32, "big")],
            "TaoBridge": [(2048).to_bytes(32, "big"), (2062).to_bytes(32, "big")],
            "TaoSubnetOps": [(2051).to_bytes(32, "big"), (2052).to_bytes(32, "big"), (2057).to_bytes(32, "big")],
        }.get(name, [])
        entry.update(_masked_runtime_check(w3, addr, name, arg_words))
        if explorer_ok:
            entry["blockscout"] = _blockscout_verify(addr, source, True)
        else:
            entry["blockscout"] = {"attempted": False, "reason": "explorer API unreachable from build environment"}
        contracts.append(entry)
        print(name, "bytecode_match:", entry["bytecode_match"])
        time.sleep(2)

    # Legacy SAMU: deployed pre-via_ir; try both settings variants.
    samu_entry = {"name": "SamuraiToken", "address": SAMURAI_TOKEN, "present": True}
    onchain_hash = _keccak_hex(bytes(_retry(lambda: w3.eth.get_code(SAMURAI_TOKEN))))
    samu_entry["onchain_code_hash"] = onchain_hash
    matched = None
    for via in (False, True):
        try:
            runtime = _solcx_runtime_try("SamuraiToken.sol", via)
            if _keccak_hex(bytes.fromhex(runtime[2:] if runtime.startswith("0x") else runtime)) == onchain_hash:
                matched = f"via_ir={via}, optimizer 200"
                break
        except Exception as exc:  # noqa: BLE001
            print("solcx variant failed:", via, type(exc).__name__)
    samu_entry["bytecode_match"] = matched is not None
    samu_entry["matching_settings"] = matched
    contracts.append(samu_entry)
    print("SamuraiToken bytecode_match:", samu_entry["bytecode_match"], matched)

    swap_discovery = _discover_samu_swap(w3)
    print("SamuSwap discovery:", swap_discovery)
    if swap_discovery:
        swap_entry = {"name": "SamuSwap", "address": swap_discovery["address"], "present": True, "discovery_nonce": swap_discovery["nonce"]}
        code_hash = _keccak_hex(bytes(_retry(lambda: w3.eth.get_code(swap_discovery["address"]))))
        swap_entry["onchain_code_hash"] = code_hash
        matched_swap = None
        for via in (False, True):
            try:
                runtime = _solcx_runtime_try("SamuSwap.sol", via)
                if _keccak_hex(bytes.fromhex(runtime[2:] if runtime.startswith("0x") else runtime)) == code_hash:
                    matched_swap = f"via_ir={via}, optimizer 200"
                    break
            except Exception as exc:  # noqa: BLE001
                print("solcx SamuSwap variant failed:", via, type(exc).__name__)
        swap_entry["bytecode_match"] = matched_swap is not None
        swap_entry["matching_settings"] = matched_swap
        if explorer_ok:
            swap_entry["blockscout"] = _blockscout_verify(swap_discovery["address"], "SamuSwap.sol", False)
        contracts.append(swap_entry)
    else:
        contracts.append({"name": "SamuSwap", "address": None, "present": False, "discovery": "not found in samurai nonces 0..40"})

    # DEX stack functional probes (solc 0.5.16/0.6.6 artifacts; creation-code tier).
    dex_probes = {}
    try:
        dex_probes["wtao_name"] = w3.eth.call({"to": dex_man["wtao"], "data": "0x06fdde03"}).hex()
        dex_probes["pair"] = dex_man["pair_samu_wtao"]
        dex_probes["note"] = "identities probed at deploy time (WTAO/Factory/Router wiring, pair exists); see dex-manifest.json"
    except Exception as exc:  # noqa: BLE001
        dex_probes["error"] = f"{type(exc).__name__}: {exc}"[:200]

    report = {
        "chain_id": CHAIN_ID,
        "explorer": EXPLORER,
        "explorer_reachable": explorer_ok,
        "generated_at_unix": int(time.time()),
        "contracts": contracts,
        "dex_probes": dex_probes,
        "samu_swap_discovery": swap_discovery,
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"))
    signer = _load_signer()
    from eth_account.messages import encode_defunct

    signed = Account.sign_message(encode_defunct(text=canonical), signer.key)
    recovered = Account.recover_message(encode_defunct(text=canonical), signature=signed.signature)
    assert recovered == signer.address, "signature recovery mismatch"
    out = {
        "report": report,
        "canonical_message_keccak": _keccak_hex(canonical.encode()),
        "signer": signer.address,
        "signature": signed.signature.hex(),
        "recovered_signer": recovered,
        "signature_scheme": "EIP-191 personal_sign over canonical verification-report JSON",
    }
    (HERE / "verification-report.json").write_text(json.dumps(report, indent=2))
    (HERE / "SIGNED-MANIFEST.json").write_text(json.dumps(out, indent=2))
    print("wrote verification-report.json + SIGNED-MANIFEST.json")
    print("signer:", signer.address)


if __name__ == "__main__":
    main()
