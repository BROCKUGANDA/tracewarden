"""Subnet chain reads come from the chain reader, never from synthesized data."""

from __future__ import annotations

from datetime import UTC, datetime

from tracewarden_api.problems import ProblemError
from tracewarden_api.routers.subnet import get_chain_reader
from tracewarden_api.services.chain import NeuronRecord, SubnetSnapshot, WeightRow
from tests.conftest import auth


def _neuron(uid: int, hotkey: str, *, validator: bool, stake: float, emission: float) -> NeuronRecord:
    return NeuronRecord(
        uid=uid,
        hotkey=hotkey,
        coldkey=f"cold-{hotkey}",
        stake=stake,
        incentive=0.5 if validator else 0.2,
        emission=emission,
        rank=0.4,
        trust=0.3,
        consensus=0.2,
        validator_permit=validator,
        active=True,
    )


class FakeChain:
    def __init__(self) -> None:
        self.seen_netuid: int | None = None

    def snapshot(self, netuid: int) -> SubnetSnapshot:
        self.seen_netuid = netuid
        return SubnetSnapshot(
            netuid=netuid,
            block=1234,
            captured_at=datetime(2026, 1, 1, tzinfo=UTC),
            neurons=(
                _neuron(0, "5Fval", validator=True, stake=10.0, emission=1.0),
                _neuron(1, "5Fminer", validator=False, stake=2.0, emission=0.5),
            ),
            weights=(WeightRow(validator_uid=0, weights=((1, 1.0),)),),
        )


class DownChain:
    def snapshot(self, netuid: int) -> SubnetSnapshot:
        raise ProblemError(
            503,
            "chain-unavailable",
            "Chain reads unavailable",
            detail="bittensor SDK is not installed in the API environment",
        )


def test_subnet_reads_are_served_from_the_chain_reader(client, tenants, app):
    reader = FakeChain()
    app.dependency_overrides[get_chain_reader] = lambda: reader
    try:
        overview = client.get("/api/v1/subnet/overview", headers=auth(tenants["alpha"]))
        assert overview.status_code == 200
        body = overview.json()
        assert body["netuid"] == 693
        assert reader.seen_netuid == 693
        assert body["validator_count"] == 1
        assert body["miner_count"] == 1
        assert body["total_stake"] == 12.0

        nodes = client.get("/api/v1/subnet/nodes?role=miner", headers=auth(tenants["alpha"]))
        assert nodes.status_code == 200
        assert nodes.json()["total"] == 1
        assert nodes.json()["items"][0]["hotkey"] == "5Fminer"

        weights = client.get("/api/v1/subnet/weights", headers=auth(tenants["alpha"]))
        assert weights.status_code == 200
        row = weights.json()["rows"][0]
        assert row["validator_hotkey"] == "5Fval"
        assert row["weights"][0] == {"target_uid": 1, "target_hotkey": "5Fminer", "weight": 1.0}

        emissions = client.get("/api/v1/subnet/emissions", headers=auth(tenants["alpha"]))
        assert emissions.status_code == 200
        assert [row["hotkey"] for row in emissions.json()] == ["5Fval", "5Fminer"]
    finally:
        app.dependency_overrides.clear()


def test_chain_unavailable_is_a_503_not_invented_data(client, tenants, app):
    app.dependency_overrides[get_chain_reader] = lambda: DownChain()
    try:
        response = client.get("/api/v1/subnet/nodes", headers=auth(tenants["alpha"]))
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json()["type"].endswith("chain-unavailable")
