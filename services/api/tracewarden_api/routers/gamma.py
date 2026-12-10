"""Public gamma balance endpoint (chain data; no tenant data).

Declared as the `balance` URL in the subnet service document
(https://tracewarden.aiazimara.com/services.json) so gamma clients can
check what a hotkey can still spend at TRACEWARDEN on netuid 693.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from tracewarden_api.config import Settings
from tracewarden_api.deps import get_settings_dep
from tracewarden_api.services.gamma import GammaReader, SdkGammaReader

router = APIRouter(prefix="/gamma", tags=["gamma"])


def get_gamma_reader(settings: Settings = Depends(get_settings_dep)) -> GammaReader:
    return SdkGammaReader(network=settings.gamma_network)


@router.get("/balance")
def gamma_balance(
    hotkey: str = Query(min_length=1, max_length=64),
    netuid: int | None = Query(default=None, ge=0, le=10_000),
    settings: Settings = Depends(get_settings_dep),
    reader: GammaReader = Depends(get_gamma_reader),
) -> dict:
    resolved_netuid = settings.gamma_netuid if netuid is None else netuid
    deposit = reader.deposit(resolved_netuid, hotkey)
    spent = reader.spent_at_service(resolved_netuid, hotkey, settings.gamma_service_hotkey)
    return {
        "hotkey": hotkey,
        "netuid": resolved_netuid,
        "service_hotkey": settings.gamma_service_hotkey,
        "deposit": deposit,
        "balance_gamma": deposit["balance_gamma"] if deposit else "0",
        "spendable_gamma": deposit["spendable_gamma"] if deposit else "0",
        "spent_at_service_gamma": spent,
    }
