import math

import numpy as np
import pytest

from regdoc.evaluation.conformal import coverage_at, crc_threshold


def test_hand_computed_threshold():
    # 19 canaries scored 1..19, alpha=0.1 -> need (violations+1)/20 <= 0.1 -> violations <= 1
    # Smallest lambda with at most one canary scoring >= lambda is 19.
    res = crc_threshold(list(range(1, 20)), alpha=0.1)
    assert res.threshold == 19
    assert res.calibration_violation_rate == pytest.approx(1 / 19)
    assert res.min_feasible_alpha == pytest.approx(0.05)


def test_always_abstain_when_alpha_is_tight():
    # n=9, alpha=0.1 -> need violations+1 <= 1 -> zero violations -> threshold above max (inf)
    res = crc_threshold(list(range(1, 10)), alpha=0.1)
    assert math.isinf(res.threshold)


def test_alpha_below_floor_raises():
    with pytest.raises(ValueError):
        crc_threshold([0.1, 0.2, 0.3], alpha=0.1)  # 1/(n+1) = 0.25


def test_guarantee_holds_empirically_on_exchangeable_data():
    # Simulate: calibrate on 40 canaries, evaluate on fresh canaries from the same distribution.
    rng = np.random.default_rng(0)
    alpha, rates = 0.15, []
    for _ in range(500):
        cal = rng.normal(0.4, 0.1, size=40)
        new = rng.normal(0.4, 0.1, size=200)
        lam = crc_threshold(cal, alpha).threshold
        rates.append(np.mean(new >= lam))
    assert np.mean(rates) <= alpha + 0.01


def test_coverage_at():
    assert coverage_at([0.2, 0.5, 0.9, 0.95], 0.5) == pytest.approx(0.75)
