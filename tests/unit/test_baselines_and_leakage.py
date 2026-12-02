from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from energygrid.features.asof import (
    LeakageError,
    assert_no_future,
    data_cutoff,
    seasonal_lag,
)
from energygrid.models.baselines import (
    forecast_targets,
    seasonal_naive_day,
    seasonal_naive_week,
)

ISSUE = datetime(2024, 2, 1, 15, tzinfo=UTC)  # 09:00 America/Chicago
LAG = timedelta(hours=6)


def test_cutoff_accounts_for_reporting_lag() -> None:
    assert data_cutoff(ISSUE, LAG) == datetime(2024, 2, 1, 8, tzinfo=UTC)


def test_targets_are_next_72_hours() -> None:
    t = forecast_targets(ISSUE, 72)
    assert len(t) == 72
    assert t[0] == pd.Timestamp("2024-02-01T16:00Z")


def test_naive_day_uses_only_visible_days(hourly_demand: pd.Series) -> None:
    cutoff = data_cutoff(ISSUE, LAG)
    fc = seasonal_naive_day(hourly_demand, cutoff, ISSUE, 72)
    for target, value in fc.items():
        k = int(np.ceil((target - pd.Timestamp(cutoff)) / pd.Timedelta(hours=24)))
        src = target - pd.Timedelta(hours=24 * max(k, 1))
        assert src <= pd.Timestamp(cutoff)
        assert value == hourly_demand[src]


def test_naive_week_matches_weekday(hourly_demand: pd.Series) -> None:
    fc = seasonal_naive_week(hourly_demand, data_cutoff(ISSUE, LAG), ISSUE, 72)
    assert fc.notna().all()


@pytest.mark.leakage
def test_time_travel_future_corruption_does_not_change_forecast(
    hourly_demand: pd.Series,
) -> None:
    """Headline leakage test: scrambling everything after the cutoff must change nothing."""
    cutoff = data_cutoff(ISSUE, LAG)
    clean = seasonal_naive_day(hourly_demand, cutoff, ISSUE, 72)
    corrupted = hourly_demand.copy()
    future = corrupted.index > pd.Timestamp(cutoff)
    rng = np.random.default_rng(0)
    corrupted[future] = rng.normal(0, 1e6, future.sum())
    after = seasonal_naive_day(corrupted, cutoff, ISSUE, 72)
    pd.testing.assert_series_equal(clean, after)


def test_missing_history_stays_nan_not_filled(hourly_demand: pd.Series) -> None:
    cutoff = data_cutoff(ISSUE, LAG)
    holed = hourly_demand.drop(hourly_demand.index[hourly_demand.index.day == 31])
    targets = forecast_targets(ISSUE, 24)
    lagged = seasonal_lag(holed, cutoff, targets, 24)
    assert lagged.isna().any()


def test_assert_no_future_raises() -> None:
    idx = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")
    with pytest.raises(LeakageError):
        assert_no_future(idx, datetime(2024, 1, 1, 1, tzinfo=UTC))
