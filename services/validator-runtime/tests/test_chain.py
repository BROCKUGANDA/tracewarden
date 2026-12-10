"""Chain adapter: local client semantics and the Bittensor seam."""

from __future__ import annotations

import pytest

from tracewarden_validator.chain import (
    ChainClient,
    ChallengeRotation,
    LocalChainClient,
)
from tracewarden_validator.chain.bittensor_client import (
    BittensorChainClient,
    BittensorChainError,
    WalletUnavailable,
)


def test_local_client_is_a_chain_client():
    assert isinstance(LocalChainClient(), ChainClient)


def test_registration_is_idempotent_and_assigns_uids():
    chain = LocalChainClient()
    a = chain.register("hk-a", 1, "http://a")
    b = chain.register("hk-b", 1, "http://b")
    again = chain.register("hk-a", 1, "http://ignored")
    assert a.uid == 0 and b.uid == 1 and again.uid == 0
    assert chain.registration("hk-a", 1).registered
    assert not chain.registration("hk-z", 1).registered


def test_registration_requires_endpoint():
    with pytest.raises(ValueError):
        LocalChainClient().register("hk", 1, "")


def test_metagraph_reflects_registrations_only():
    chain = LocalChainClient()
    chain.register("hk-b", 1, "http://b")
    chain.register("hk-a", 1, "http://a")
    chain.register("other-net", 2, "http://x")
    snap = chain.metagraph(1)
    assert [m.hotkey for m in snap.miners] == ["hk-b", "hk-a"]  # by uid
    assert snap.netuid == 1 and snap.block == chain.block


def test_submit_weights_rejects_unregistered():
    chain = LocalChainClient()
    chain.register("hk-a", 1, "http://a")
    with pytest.raises(ValueError, match="unregistered"):
        chain.submit_weights(1, {"hk-a": 100, "ghost": 50})


def test_submit_weights_recorded():
    chain = LocalChainClient()
    chain.register("hk-a", 1, "http://a")
    sub = chain.submit_weights(1, {"hk-a": 65535})
    assert sub.weights == {"hk-a": 65535}
    assert chain.last_weight_submission(1) == sub
    assert chain.weight_submissions(1) == (sub,)


def test_challenge_rotation_defaults_and_set():
    chain = LocalChainClient()
    assert chain.challenge_rotation(1).rotation_id == "rotation-0"
    chain.set_challenge_rotation(1, ChallengeRotation(rotation_id="r1", challenge_ids=("c1",)))
    assert chain.challenge_rotation(1).rotation_id == "r1"


def test_block_only_advances_on_mutation():
    chain = LocalChainClient(genesis_block=10)
    assert chain.block == 10
    chain.register("hk", 1, "http://x")
    assert chain.block == 11


def test_bittensor_client_conforms_and_needs_nothing_fake():
    client = BittensorChainClient(network="test")
    assert isinstance(client, ChainClient)
    assert client.chain_url == "wss://test.finney.opentensor.ai:443"
    with pytest.raises(BittensorChainError, match="unknown network"):
        BittensorChainClient(network="not-a-network")


def test_bittensor_write_ops_require_a_wallet(tmp_path, monkeypatch):
    """Weight submission refuses without wallet files — never fakes a tx."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("BT_WALLET_NAME", raising=False)
    monkeypatch.delenv("BT_WALLET_HOTKEY", raising=False)
    client = BittensorChainClient(network="test")
    with pytest.raises(WalletUnavailable, match="btcli wallet new_hotkey"):
        client.submit_weights(1, {"5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY": 100})
    with pytest.raises(WalletUnavailable):
        client.register("hk", 1, "http://x")


def test_bittensor_submit_rejects_empty():
    client = BittensorChainClient(network="test")
    with pytest.raises(ValueError, match="empty"):
        client.submit_weights(1, {})


def test_bittensor_sdk_import_is_lazy():
    """The module imports (and constructs) without the bittensor SDK."""
    client = BittensorChainClient(network="local")
    assert client.chain_url == "ws://127.0.0.1:9944"


def test_bittensor_live_testnet_metagraph():
    """Live read-only query against the Bittensor testnet.

    Skipped when the SDK is absent or the endpoint is unreachable; when it
    runs it asserts real chain data, never fixtures.
    """
    pytest.importorskip("bittensor")
    client = BittensorChainClient(network="test")
    try:
        snap = client.metagraph(1)
    except BittensorChainError as exc:  # network down
        pytest.skip(f"testnet unreachable: {exc}")
    assert snap.netuid == 1
    assert snap.block > 0
    for miner in snap.miners:
        assert miner.base_url.startswith("http://")
        assert miner.uid >= 0


def test_bittensor_live_plan_weights_refuses_until_funded():
    """Live plan of set_weights through the documented intent pipeline.

    Plans (never executes) a weight submission for the local wallet. With no
    wallet files it skips; with the unfunded testnet wallet it must refuse
    loudly with the SDK's preflight error - registration or balance - and
    spend nothing.
    """
    from pathlib import Path

    pytest.importorskip("bittensor")
    # Use the generated TRACEWARDEN testnet wallet when it exists on this
    # machine; skip otherwise (the refusal path needs real wallet files).
    wallet_dir = Path.home() / ".bittensor" / "wallets" / "tracewarden" / "hotkeys"
    if not wallet_dir.exists():
        pytest.skip(f"no tracewarden wallet at {wallet_dir}")
    hotkey_name = next((p.name for p in wallet_dir.iterdir() if p.is_file()), None)
    if hotkey_name is None:
        pytest.skip(f"no hotkey file in {wallet_dir}")
    client = BittensorChainClient(
        network="test", wallet_name="tracewarden", wallet_hotkey=hotkey_name
    )
    try:
        client.submit_weights(1, {"5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY": 100})
    except WalletUnavailable as exc:  # no wallet on this machine
        pytest.skip(f"no local wallet: {exc}")
    except BittensorChainError as exc:
        # Expected with an unfunded/unregistered hotkey: plan or preflight
        # refuses with a machine-readable reason before anything is spent.
        message = str(exc).lower()
        assert any(
            token in message
            for token in ("not registered", "insufficient", "balance", "rate limit", "permit")
        ), f"unexpected refusal: {exc}"
    else:
        raise AssertionError("planning with an unfunded wallet must not succeed")


DEVNET_COLDKEY = "5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf"
DEVNET_HOTKEY = "5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH"
DEVNET_NETUID = 3


def _devnet_wallet():
    """Return the devnet-funded tracewarden client, or skip."""
    from pathlib import Path

    pytest.importorskip("bittensor")
    wallet_dir = Path.home() / ".bittensor" / "wallets" / "tracewarden" / "hotkeys"
    if not wallet_dir.exists():
        pytest.skip(f"no tracewarden wallet at {wallet_dir}")
    # Prefer the devnet-funded "default" hotkey: iterdir order is arbitrary and
    # other hotkeys in the wallet (e.g. a testnet miner) are not on devnet.
    names = {p.name for p in wallet_dir.iterdir() if p.is_file()}
    hotkey_name = "default" if "default" in names else next(iter(names), None)
    if hotkey_name is None:
        pytest.skip(f"no hotkey file in {wallet_dir}")
    return BittensorChainClient(
        network="devnet", wallet_name="tracewarden", wallet_hotkey=hotkey_name
    )


def test_bittensor_live_devnet_registration_on_chain():
    """The devnet bring-up is real: our hotkey sits in the netuid 3 metagraph.

    Registered as UID 276 (tx 2045821-0007); this reads the live metagraph
    and asserts the registration rather than trusting a log line.
    """
    client = _devnet_wallet()
    try:
        info = client.registration(DEVNET_HOTKEY, DEVNET_NETUID)
    except BittensorChainError as exc:  # network down
        pytest.skip(f"devnet unreachable: {exc}")
    assert info.registered
    assert info.uid == 276
    assert info.stake > 0


def test_bittensor_live_devnet_weight_submission():
    """Submit real weights on devnet through BittensorChainClient.

    Success asserts a confirmed tx; a subnet weight-rate-limit refusal
    (100-block window per key) skips until the window reopens. Any other
    chain rejection fails the test - the pipeline is supposed to work here.
    """
    client = _devnet_wallet()
    try:
        submission = client.submit_weights(
            DEVNET_NETUID, {DEVNET_HOTKEY: 65535}
        )
    except BittensorChainError as exc:
        if "rate limit" in str(exc).lower():
            pytest.skip(f"weight rate limit window closed: {exc}")
        raise
    assert submission.tx_hash
    assert submission.block > 0
    assert submission.weights == {DEVNET_HOTKEY: 65535}


def test_bittensor_live_devnet_weight_row_readback():
    """The submitted weights are public on chain (post commit-reveal reveal).

    Devnet netuid 3 runs commit-reveal, so a fresh submission is hidden for
    one reveal period; the chain then auto-reveals and this read-back sees
    the row (verified: Weights[3][276] = [(276, 65535)], tx 2045927-0006).
    """
    client = _devnet_wallet()
    try:
        last = client.last_weight_submission(DEVNET_NETUID)
    except BittensorChainError as exc:  # network down
        pytest.skip(f"devnet unreachable: {exc}")
    except WalletUnavailable as exc:
        pytest.skip(f"no local wallet: {exc}")
    assert last is not None, "weight row missing after a verified submission"
    assert last.weights == {DEVNET_HOTKEY: 65535}


class _FakeNeuron:
    def __init__(self, hotkey: str, uid: int, *, permit: bool, ip: int, port: int, stake: float = 1.0):
        self.hotkey = hotkey
        self.uid = uid
        self.validator_permit = permit
        self.total_stake = stake
        self.raw = {"axon_info": {"ip": ip, "port": port}}


def _fake_neuron_client(monkeypatch, neurons):
    client = BittensorChainClient(network="local")
    monkeypatch.setattr(client, "_neurons", lambda netuid: neurons)
    monkeypatch.setattr(client, "_current_block", lambda: 42)
    return client


def test_metagraph_dispatch_targets_exclude_validators(monkeypatch):
    """Validators hold permits; dispatching challenges to them is never right."""
    ip = 0x0A000001
    neurons = [
        _FakeNeuron("miner-a", 0, permit=False, ip=ip, port=8001),
        _FakeNeuron("validator-a", 1, permit=True, ip=ip, port=8002),
        _FakeNeuron("miner-b", 2, permit=False, ip=ip, port=8003),
    ]
    snap = _fake_neuron_client(monkeypatch, neurons).metagraph(1)
    assert [m.hotkey for m in snap.miners] == ["miner-a", "miner-b"]
    assert snap.validator_hotkeys == ("validator-a",)
    assert {m.uid for m in snap.miners} == {0, 2}


def test_metagraph_skips_neurons_without_axon(monkeypatch):
    neurons = [
        _FakeNeuron("miner-a", 0, permit=False, ip=0, port=0),
        _FakeNeuron("miner-b", 1, permit=False, ip=0x0A000001, port=8003),
    ]
    snap = _fake_neuron_client(monkeypatch, neurons).metagraph(1)
    assert [m.hotkey for m in snap.miners] == ["miner-b"]
