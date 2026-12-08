import pytest
from hypothesis import given, settings, strategies as st
from tracewarden_core.models import ScoreComponents, ScoringWeights
from tracewarden_core.scoring import (
    composite_score,
    false_positive_score,
    latency_reliability_score,
)

UNIT = st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)


def components(**kw) -> ScoreComponents:
    base = dict(detection=0.5, evidence=0.5, remediation=0.5, calibration=0.5, false_positive=0.5, latency_reliability=0.5)
    return ScoreComponents(**(base | kw))


def test_weights_must_sum_to_one():
    with pytest.raises(ValueError):
        ScoringWeights(detection=0.5)


def test_composite_of_uniform_components_is_that_value():
    assert composite_score(components(), ScoringWeights()) == pytest.approx(0.5)


@settings(max_examples=50)
@given(detection=UNIT, evidence=UNIT, remediation=UNIT, calibration=UNIT, false_positive=UNIT, latency_reliability=UNIT)
def test_composite_is_bounded(detection, evidence, remediation, calibration, false_positive, latency_reliability):
    c = ScoreComponents(
        detection=detection,
        evidence=evidence,
        remediation=remediation,
        calibration=calibration,
        false_positive=false_positive,
        latency_reliability=latency_reliability,
    )
    assert 0.0 <= composite_score(c, ScoringWeights()) <= 1.0


def test_perfect_components_score_one():
    c = ScoreComponents(**{k: 1.0 for k in ScoreComponents.model_fields})
    assert composite_score(c, ScoringWeights()) == pytest.approx(1.0)


def test_latency_degrades_to_zero_at_deadline():
    assert latency_reliability_score(0, 1000) == pytest.approx(1.0)
    assert latency_reliability_score(1000, 1000) == 0.0
    assert latency_reliability_score(500, 1000) == pytest.approx(0.5)


def test_latency_scaled_by_availability():
    assert latency_reliability_score(0, 1000, availability=0.5) == pytest.approx(0.5)


def test_false_positive_score():
    assert false_positive_score(0, 0) == 1.0
    assert false_positive_score(5, 5) == pytest.approx(0.5)
    assert false_positive_score(0, 4) == 0.0
