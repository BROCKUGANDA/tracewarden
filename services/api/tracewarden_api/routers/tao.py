"""TAO EVM contract registry, balances, and unsigned tx building.

Reads are tenant-authenticated; tx building additionally requires the
analyst role. The API never signs: handlers return unsigned transactions
for a browser wallet (see services/tao.py build_tx).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from tracewarden_api.config import Settings
from tracewarden_api.deps import get_principal, get_settings_dep
from tracewarden_api.problems import ProblemError
from tracewarden_api.services.tao import RpcTaoReader, TaoReader, build_tx
from tracewarden_api.tao_registry import REGISTRY

router = APIRouter(prefix="/tao", tags=["tao"])


def get_tao_reader(settings: Settings = Depends(get_settings_dep)) -> TaoReader:
    return RpcTaoReader(
        {
            945: settings.tao_evm_rpc_url_test,
            964: settings.tao_evm_rpc_url_mainnet,
        }
    )


def _chain_or_default(chain_id: int | None, settings: Settings) -> int:
    resolved = settings.tao_default_chain_id if chain_id is None else chain_id
    if resolved not in REGISTRY:
        raise ProblemError(
            400, "tao-unknown-chain", "Unknown chain",
            detail=f"chain {resolved} is not supported (945 testnet, 964 mainnet)",
        )
    return resolved


@router.get("/contracts")
def tao_contracts(
    chain_id: int | None = Query(default=None),
    settings: Settings = Depends(get_settings_dep),
    principal=Depends(get_principal),
) -> dict[str, Any]:
    resolved = _chain_or_default(chain_id, settings)
    entry = REGISTRY[resolved]
    return {
        "chain_id": resolved,
        "explorer": entry["explorer"],
        "contracts": entry["contracts"],
    }


@router.get("/balances")
def tao_balances(
    address: str = Query(min_length=42, max_length=42),
    chain_id: int | None = Query(default=None),
    netuid: int = Query(default=693, ge=0, le=4294967295),
    hotkey_hex: str | None = Query(default=None),
    settings: Settings = Depends(get_settings_dep),
    reader: TaoReader = Depends(get_tao_reader),
    principal=Depends(get_principal),
) -> dict[str, Any]:
    resolved = _chain_or_default(chain_id, settings)
    return reader.balances(address, resolved, netuid, hotkey_hex)


class TxBuildRequest(BaseModel):
    action: str
    chain_id: int | None = None
    from_address: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)


@router.post("/tx-builder")
def tao_tx_builder(
    body: TxBuildRequest,
    settings: Settings = Depends(get_settings_dep),
    reader: TaoReader = Depends(get_tao_reader),
    principal=Depends(get_principal),
) -> dict[str, Any]:
    if not principal.has_role("analyst"):
        raise ProblemError(
            403, "tao-role-required", "Analyst role required",
            detail="building transactions requires the analyst role or above",
        )
    resolved = _chain_or_default(body.chain_id, settings)
    # Gas/rebalance reads are advisory and need a sender: without a
    # from_address the builder stays fully offline (also keeps tests hermetic).
    safe_reader: TaoReader | None = reader if body.from_address else None
    return build_tx(body.action, resolved, body.params or {}, safe_reader, body.from_address)
