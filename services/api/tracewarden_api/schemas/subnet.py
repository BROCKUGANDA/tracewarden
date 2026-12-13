"""Subnet chain-read schemas (metagraph, weights, emissions)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class NeuronOut(BaseModel):
    uid: int
    hotkey: str
    coldkey: str
    role: Literal["validator", "miner"]
    stake: float
    incentive: float
    emission: float
    rank: float
    trust: float
    consensus: float
    validator_permit: bool
    active: bool


class SubnetOverviewOut(BaseModel):
    netuid: int
    network: str
    block: int
    captured_at: datetime
    validator_count: int
    miner_count: int
    active_miner_count: int
    total_stake: float
    total_emission: float


class WeightEntryOut(BaseModel):
    target_uid: int
    target_hotkey: str | None
    weight: float


class WeightRowOut(BaseModel):
    validator_uid: int
    validator_hotkey: str | None
    weights: list[WeightEntryOut]


class SubnetWeightsOut(BaseModel):
    netuid: int
    block: int
    captured_at: datetime
    rows: list[WeightRowOut]


class EmissionOut(BaseModel):
    uid: int
    hotkey: str
    role: Literal["validator", "miner"]
    stake: float
    incentive: float
    emission: float
