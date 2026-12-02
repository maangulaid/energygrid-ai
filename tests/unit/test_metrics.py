from __future__ import annotations

import math

import pytest

from energygrid.evaluation.metrics import interval_coverage, mae, rmse, skill_score, wape


def test_hand_computed_metrics() -> None:
    y, p = [100.0, 200.0, 300.0], [110.0, 190.0, 330.0]
    assert mae(y, p) == pytest.approx(50 / 3)
    assert rmse(y, p) == pytest.approx(math.sqrt((100 + 100 + 900) / 3))
    assert wape(y, p) == pytest.approx(50 / 600)


def test_wape_zero_denominator_returns_none() -> None:
    assert wape([0.0, 0.0], [1.0, 2.0]) is None


def test_nans_are_excluded_pairwise() -> None:
    assert mae([1.0, float("nan"), 3.0], [2.0, 5.0, float("nan")]) == pytest.approx(1.0)


def test_skill_and_coverage() -> None:
    assert skill_score(90.0, 100.0) == pytest.approx(0.10)
    assert interval_coverage([1, 5, 10], [0, 0, 0], [2, 4, 20]) == pytest.approx(2 / 3)


def test_shape_mismatch_raises() -> None:
    with pytest.raises(ValueError, match="shape mismatch"):
        mae([1.0], [1.0, 2.0])
