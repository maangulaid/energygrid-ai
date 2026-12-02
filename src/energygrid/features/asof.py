"""As-of (issue-time) correctness primitives.

The core rule of this project: a forecast issued at time T may only use demand observed
at or before the data cutoff C(T) = T - reporting_lag, weather forecasts issued at or
before T, and calendar information. Everything in features/ must go through these helpers.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from energygrid.timeutils import ensure_utc, floor_hour


class LeakageError(AssertionError):
    """Raised when data from after the cutoff would be used."""


def data_cutoff(issue_time: datetime, reporting_lag: timedelta) -> datetime:
    """Latest hour-beginning timestamp whose value is assumed published by issue_time."""
    return floor_hour(ensure_utc(issue_time) - reporting_lag) - timedelta(hours=1)


def truncate_to_cutoff(series: pd.Series, cutoff: datetime) -> pd.Series:
    """Return only observations at or before cutoff (index must be tz-aware UTC)."""
    return series.loc[series.index <= pd.Timestamp(ensure_utc(cutoff))]


def assert_no_future(index: pd.DatetimeIndex, cutoff: datetime) -> None:
    if len(index) and index.max() > pd.Timestamp(ensure_utc(cutoff)):
        raise LeakageError(f"Data after cutoff {cutoff.isoformat()}: max={index.max()}")


def seasonal_lag(
    series: pd.Series,
    cutoff: datetime,
    targets: Iterable[pd.Timestamp],
    period_hours: int,
    min_periods: int = 1,
) -> pd.Series:
    """For each target t, the value at t - k*period for the smallest k >= min_periods
    such that t - k*period <= cutoff. Missing values stay NaN (never filled silently).
    """
    visible = truncate_to_cutoff(series, cutoff)
    c = pd.Timestamp(ensure_utc(cutoff))
    period = pd.Timedelta(hours=period_hours)
    out: dict[pd.Timestamp, float] = {}
    for t in targets:
        k = max(min_periods, int(np.ceil((t - c) / period)))
        src = t - k * period
        val = visible.get(src, np.nan)
        out[t] = float(val) if pd.notna(val) else np.nan
    return pd.Series(out, dtype="float64", name=f"seasonal_lag_{period_hours}h")
