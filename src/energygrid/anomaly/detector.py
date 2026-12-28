"""Flag hours where demand was far from the model's own next-day forecast.

The score is a robust z-score: how many typical errors away from the recent median error.
Median and MAD are used because one wild hour would distort a mean and standard deviation.
A flag means "look here", not "something broke".
"""

from __future__ import annotations

import numpy as np
import pandas as pd

THRESHOLD = 5.0
WINDOW_DAYS = 30


def score(actual: pd.Series, expected: pd.Series, window_days: int = WINDOW_DAYS) -> pd.Series:
    """Score each hour against the previous `window_days`, never including the same day."""
    err = actual - expected
    past = err.shift(24).rolling(24 * window_days, min_periods=24 * 14)
    median = past.median()
    mad = past.apply(lambda x: float(np.nanmedian(np.abs(x - np.nanmedian(x)))), raw=True)
    return ((err - median) / (1.4826 * mad)).rename("score")


def injection_test(
    actual: pd.Series,
    expected: pd.Series,
    size: float,
    n: int = 100,
    threshold: float = THRESHOLD,
    seed: int = 7,
) -> float:
    """Share of planted errors (demand off by `size`, e.g. 0.2 = 20%) that get flagged."""
    base = score(actual, expected)
    rng = np.random.default_rng(seed)
    spots = rng.choice(np.flatnonzero(base.notna().to_numpy()), n, replace=False)
    signs = rng.choice([-1.0, 1.0], n)
    err = (actual - expected).to_numpy()
    # Recover the scale used at each spot so one planted error cannot affect another.
    shifted = err[spots] + signs * size * actual.to_numpy()[spots]
    past = (actual - expected).shift(24).rolling(24 * WINDOW_DAYS, min_periods=24 * 14)
    median = past.median().to_numpy()[spots]
    scale = (err[spots] - median) / base.to_numpy()[spots]
    return float(np.mean(np.abs((shifted - median) / scale) >= threshold))
