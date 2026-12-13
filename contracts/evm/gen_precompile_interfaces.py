#!/usr/bin/env python3
"""Generate Solidity interfaces for every Bittensor EVM precompile.

Source of truth: the ABI JSONs vendored in ./abi (copied from the installed
bittensor SDK package ``bittensor/evm/abi``, itself vendored from subtensor's
``precompiles/src/solidity/*.abi``) plus the SDK catalog's index-to-address
mapping. Address = index zero-padded to 40 hex chars, e.g. staking-v2 index
2053 (0x805) lives at 0x0000000000000000000000000000000000000805.

Tuple inputs/outputs become generated structs (ABI-compatible). Depth over
2 collapses to bytes32 with a DEEP-TUPLE-PLACEHOLDER marker: verify against
the ABI JSON before calling such a function from Solidity; the Python ops
tool encodes from the ABI JSONs directly and is authoritative for those.

Regenerate: python3 gen_precompile_interfaces.py
Output: src/precompiles/PrecompileInterfaces.sol
"""

from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ABI_DIR = HERE / "abi"
OUT = HERE / "src" / "precompiles" / "PrecompileInterfaces.sol"

# (catalog name, index, abi file, interface name, address-constant name)
CATALOG = [
    ("balance-transfer", 2048, "balanceTransfer.json", "IBalanceTransfer", "BALANCE_TRANSFER"),
    ("staking", 2049, "staking.json", "IStakingV1", "STAKING_V1"),
    ("metagraph", 2050, "metagraph.json", "IMetagraph", "METAGRAPH"),
    ("subnet", 2051, "subnet.json", "ISubnet", "SUBNET"),
    ("neuron", 2052, "neuron.json", "INeuron", "NEURON"),
    ("staking-v2", 2053, "stakingV2.json", "IStakingV2", "STAKING_V2"),
    ("uid-lookup", 2054, "uidLookup.json", "IUidLookup", "UID_LOOKUP"),
    ("alpha", 2056, "alpha.json", "IAlpha", "ALPHA"),
    ("crowdloan", 2057, "crowdloan.json", "ICrowdloan", "CROWDLOAN"),
    ("leasing", 2058, "leasing.json", "ILeasing", "LEASING"),
    ("proxy", 2059, "proxy.json", "IProxy", "PROXY"),
    ("address-mapping", 2060, "addressMapping.json", "IAddressMapping", "ADDRESS_MAPPING"),
    ("voting-power", 2061, "votingPower.json", "IVotingPower", "VOTING_POWER"),
    ("balance", 2062, "balance.json", "IBalance", "BALANCE"),
    ("scheduler", 2063, "scheduler.json", "IScheduler", "SCHEDULER"),
    ("drand", 2064, "drand.json", "IDrand", "DRAND"),
    ("timestamp", 2065, "timestamp.json", "ITimestamp", "TIMESTAMP"),
    ("runtime-configuration", 2066, "runtimeConfiguration.json", "IRuntimeConfiguration", "RUNTIME_CONFIGURATION"),
    ("precompile-registry", 2067, "registry.json", "IPrecompileRegistry", "PRECOMPILE_REGISTRY"),
    ("gamma", 2068, "gamma.json", "IGamma", "GAMMA"),
    ("ed25519-verify", 1026, "ed25519Verify.json", "IEd25519Verify", "ED25519_VERIFY"),
    ("sr25519-verify", 1027, "sr25519Verify.json", "ISr25519Verify", "SR25519_VERIFY"),
]

KEYWORDS = {
    "from", "to", "is", "as", "var", "function", "event", "error", "return",
    "storage", "memory", "calldata", "external", "internal", "private",
    "public", "view", "payable", "pure", "virtual", "override", "constant",
    "immutable", "indexed", "anonymous", "pragma", "contract", "interface",
    "library", "struct", "enum", "mapping", "new", "delete", "emit",
    "revert", "try", "catch", "if", "else", "for", "while", "do", "switch",
    "case", "default", "break", "continue",
}


def _is_ref(t: str) -> bool:
    return t in ("string", "bytes") or t.endswith("[]") or "Tuple" in t


def sanitize(name: str, fallback: str) -> str:
    if not name or not re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", name) or name in KEYWORDS:
        return fallback
    return name


class StructGen:
    def __init__(self, prefix: str) -> None:
        self.prefix = prefix
        self.counter = 0
        self.defs: list[str] = []
        self.placeholders: list[str] = []

    def type_of(self, abi_type: dict, depth: int = 0) -> str:
        t = abi_type.get("type", "")
        if t == "tuple":
            return self._struct(abi_type, depth)
        if t == "tuple[]":
            return self._struct(abi_type, depth) + "[]"
        return t

    def _struct(self, abi_type: dict, depth: int) -> str:
        if depth > 2:
            self.placeholders.append("DEEP-TUPLE-PLACEHOLDER")
            return "bytes32"
        self.counter += 1
        sname = f"{self.prefix}Tuple{self.counter}"
        fields = []
        for i, comp in enumerate(abi_type.get("components", [])):
            fname = sanitize(comp.get("name", ""), f"f{i}")
            ftype = self.type_of(comp, depth + 1)
            fields.append(f"        {ftype} {fname};")
        self.defs.append(f"    struct {sname} {{\n" + "\n".join(fields) + "\n    }")
        return sname


def gen_interface(catalog_name: str, abi_file: str, iface: str) -> str:
    abi = json.loads((ABI_DIR / abi_file).read_text())
    sg = StructGen(iface)
    fns: list[str] = []
    for entry in abi:
        if entry.get("type") != "function":
            continue
        mut = entry.get("stateMutability", "")
        suffix = " payable" if mut == "payable" else (" view" if mut in ("view", "pure") else "")
        params = []
        for i, inp in enumerate(entry.get("inputs", [])):
            ptype = sg.type_of(inp)
            pname = sanitize(inp.get("name", ""), f"arg{i}")
            loc = " calldata" if _is_ref(ptype) else ""
            params.append(f"{ptype}{loc} {pname}")
        outs = entry.get("outputs", [])
        if outs:
            ret_types = []
            for o in outs:
                ot = sg.type_of(o)
                ret_types.append(ot + " memory" if _is_ref(ot) else ot)
            ret = f" returns ({', '.join(ret_types)})"
        else:
            ret = ""
        fns.append(f"    function {entry['name']}({', '.join(params)}) external{suffix}{ret};")
    body = []
    if sg.defs:
        body.extend(sg.defs)
        body.append("")
    body.extend(fns)
    placeholder_note = ""
    if sg.placeholders:
        placeholder_note = "\n/// NOTE: contains DEEP-TUPLE-PLACEHOLDER fields (bytes32); verify encoding from abi/" + abi_file + " before use."
    return (
        f"/// @notice {catalog_name} precompile ({abi_file}).{placeholder_note}\n"
        f"interface {iface} {{\n"
        + "\n".join(body)
        + "\n}\n"
    )


def main() -> None:
    parts = [
        "// SPDX-License-Identifier: MIT",
        "pragma solidity ^0.8.24;",
        "",
        "/// GENERATED by gen_precompile_interfaces.py from abi/*.json — do not edit by hand.",
        "/// Addresses are each precompile's index in subtensor, zero-padded to 40 hex chars.",
        "",
        "library PrecompileAddresses {",
    ]
    for _name, idx, _f, _i, const_name in CATALOG:
        parts.append(
            f"    address internal constant {const_name} = address(uint160(0x{idx:x}));"
        )
    parts.append("}")
    parts.append("")
    for cat_name, _idx, abi_file, iface, _c in CATALOG:
        parts.append(gen_interface(cat_name, abi_file, iface))
        parts.append("")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(parts))
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
