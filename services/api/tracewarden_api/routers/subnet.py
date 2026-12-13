"""Subnet chain reads: metagraph overview, nodes, weights and emissions.

Every value comes from the Subtensor chain through the configured Bittensor
network. When the SDK or the chain is unavailable the endpoint answers 503
``chain-unavailable``; nothing is synthesized.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from tracewarden_api.config import Settings
from tracewarden_api.deps import Principal, get_settings_dep, require_scope
from tracewarden_api.schemas.common import Page
from tracewarden_api.schemas.subnet import (
    EmissionOut,
    NeuronOut,
    SubnetOverviewOut,
    SubnetWeightsOut,
    WeightEntryOut,
    WeightRowOut,
)
from tracewarden_api.services.chain import ChainReader, SdkChainReader, SubnetSnapshot

router = APIRouter(prefix="/subnet", tags=["subnet"])


def get_chain_reader(settings: Settings = Depends(get_settings_dep)) -> ChainReader:
    """The Subtensor chain reader; tests override this dependency."""
    return SdkChainReader(network=settings.gamma_network)


def _snapshot(reader: ChainReader, settings: Settings) -> SubnetSnapshot:
    return reader.snapshot(settings.gamma_netuid)


def _neuron_out(neuron) -> NeuronOut:
    return NeuronOut(
        uid=neuron.uid,
        hotkey=neuron.hotkey,
        coldkey=neuron.coldkey,
        role=neuron.role,
        stake=neuron.stake,
        incentive=neuron.incentive,
        emission=neuron.emission,
        rank=neuron.rank,
        trust=neuron.trust,
        consensus=neuron.consensus,
        validator_permit=neuron.validator_permit,
        active=neuron.active,
    )


@router.get("/overview", response_model=SubnetOverviewOut)
def subnet_overview(
    principal: Principal = Depends(require_scope()),
    reader: ChainReader = Depends(get_chain_reader),
    settings: Settings = Depends(get_settings_dep),
) -> SubnetOverviewOut:
    snapshot = _snapshot(reader, settings)
    validators = [n for n in snapshot.neurons if n.validator_permit]
    miners = [n for n in snapshot.neurons if not n.validator_permit]
    return SubnetOverviewOut(
        netuid=snapshot.netuid,
        network=settings.gamma_network,
        block=snapshot.block,
        captured_at=snapshot.captured_at,
        validator_count=len(validators),
        miner_count=len(miners),
        active_miner_count=sum(1 for n in miners if n.active),
        total_stake=sum(n.stake for n in snapshot.neurons),
        total_emission=sum(n.emission for n in snapshot.neurons),
    )


@router.get("/nodes", response_model=Page[NeuronOut])
def subnet_nodes(
    principal: Principal = Depends(require_scope()),
    reader: ChainReader = Depends(get_chain_reader),
    settings: Settings = Depends(get_settings_dep),
    role: Literal["miner", "validator"] | None = None,
    limit: int = Query(100, ge=1, le=512),
    offset: int = Query(0, ge=0),
) -> Page[NeuronOut]:
    snapshot = _snapshot(reader, settings)
    neurons = [n for n in snapshot.neurons if role is None or n.role == role]
    return Page(
        items=[_neuron_out(n) for n in neurons[offset : offset + limit]],
        total=len(neurons),
        limit=limit,
        offset=offset,
    )


@router.get("/weights", response_model=SubnetWeightsOut)
def subnet_weights(
    principal: Principal = Depends(require_scope()),
    reader: ChainReader = Depends(get_chain_reader),
    settings: Settings = Depends(get_settings_dep),
) -> SubnetWeightsOut:
    snapshot = _snapshot(reader, settings)
    hotkey_by_uid = {n.uid: n.hotkey for n in snapshot.neurons}
    return SubnetWeightsOut(
        netuid=snapshot.netuid,
        block=snapshot.block,
        captured_at=snapshot.captured_at,
        rows=[
            WeightRowOut(
                validator_uid=row.validator_uid,
                validator_hotkey=hotkey_by_uid.get(row.validator_uid),
                weights=[
                    WeightEntryOut(
                        target_uid=target,
                        target_hotkey=hotkey_by_uid.get(target),
                        weight=weight,
                    )
                    for target, weight in row.weights
                ],
            )
            for row in snapshot.weights
        ],
    )


@router.get("/emissions", response_model=list[EmissionOut])
def subnet_emissions(
    principal: Principal = Depends(require_scope()),
    reader: ChainReader = Depends(get_chain_reader),
    settings: Settings = Depends(get_settings_dep),
) -> list[EmissionOut]:
    snapshot = _snapshot(reader, settings)
    rows = [
        EmissionOut(
            uid=n.uid,
            hotkey=n.hotkey,
            role=n.role,
            stake=n.stake,
            incentive=n.incentive,
            emission=n.emission,
        )
        for n in snapshot.neurons
    ]
    return sorted(rows, key=lambda r: r.emission, reverse=True)
