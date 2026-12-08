import pytest
from tracewarden_core.weights import U16_MAX, normalize_weights


def test_normalized_weights_sum_to_u16_max():
    w = normalize_weights({"a": 3.0, "b": 1.0, "c": 6.0})
    assert sum(w.values()) == U16_MAX
    assert w["c"] > w["a"] > w["b"]


def test_proportional_split():
    w = normalize_weights({"a": 1.0, "b": 1.0})
    assert abs(w["a"] - w["b"]) <= 1  # rounding remainder


def test_all_zero_yields_empty():
    assert normalize_weights({"a": 0.0, "b": 0.0}) == {}


def test_negative_scores_ignored():
    w = normalize_weights({"a": 1.0, "b": -5.0})
    assert "b" not in w
    assert sum(w.values()) == U16_MAX


def test_uid_cap_keeps_top_scorers():
    scores = {f"m{i}": float(i) for i in range(10)}
    w = normalize_weights(scores, uid_max=3)
    assert set(w) <= {"m7", "m8", "m9"}
    assert sum(w.values()) == U16_MAX


def test_min_uids_enforced():
    assert normalize_weights({"a": 1.0}, min_uids=2) == {}


def test_deterministic():
    scores = {"a": 1.0, "b": 1.0, "c": 1.0}
    assert normalize_weights(scores) == normalize_weights(scores)


def test_invalid_min_uids():
    with pytest.raises(ValueError):
        normalize_weights({"a": 1.0}, min_uids=0)
