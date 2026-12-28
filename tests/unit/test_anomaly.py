from __future__ import annotations

import numpy as np
import pandas as pd

from energygrid.anomaly.detector import THRESHOLD, injection_test, score

RNG = np.random.default_rng(11)
IDX = pd.date_range("2025-01-01", periods=24 * 90, freq="h", tz="UTC")
EXPECTED = pd.Series(50_000.0, index=IDX)
ACTUAL = EXPECTED + RNG.normal(0, 1_000, len(IDX))


def test_planted_spike_is_flagged_and_normal_hours_are_not() -> None:
    spiked = ACTUAL.copy()
    spiked.iloc[1500] += 15_000
    z = score(spiked, EXPECTED).abs()
    assert z.iloc[1500] > THRESHOLD
    assert (z.drop(IDX[1500]) > THRESHOLD).sum() == 0


def test_score_uses_only_earlier_days() -> None:
    changed = ACTUAL.copy()
    changed.iloc[1000:] = 0
    before, after = score(ACTUAL, EXPECTED), score(changed, EXPECTED)
    pd.testing.assert_series_equal(before.iloc[:1000], after.iloc[:1000])


def test_bigger_errors_are_caught_more_often() -> None:
    small, large = (injection_test(ACTUAL, EXPECTED, s) for s in (0.03, 0.2))
    assert small < large
    assert large == 1.0
