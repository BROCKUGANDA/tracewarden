import pytest
from tracewarden_core.calibration import (
    brier_score,
    calibration_score,
    expected_calibration_error,
)


def test_perfect_calibration():
    # 0.0 -> wrong, 1.0 -> right: perfectly confident and correct.
    assert expected_calibration_error([0.0, 1.0], [False, True]) == pytest.approx(0.0)


def test_overconfidence_has_error():
    # Always says 1.0 but only half right.
    ece = expected_calibration_error([1.0, 1.0], [True, False])
    assert ece == pytest.approx(0.5)


def test_brier_bounds():
    assert brier_score([0.0, 1.0], [False, True]) == pytest.approx(0.0)
    assert brier_score([1.0, 0.0], [False, True]) == pytest.approx(1.0)


def test_calibration_score_is_one_minus_ece():
    assert calibration_score([1.0, 1.0], [True, False]) == pytest.approx(0.5)


def test_rejects_mismatched_lengths():
    with pytest.raises(ValueError):
        expected_calibration_error([0.5], [True, False])
    with pytest.raises(ValueError):
        brier_score([], [])


def test_rejects_out_of_range_confidence():
    with pytest.raises(ValueError):
        expected_calibration_error([1.5], [True])
