from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from energygrid.features.builder import (
    FEATURES,
    WEATHER_COLS,
    WEATHER_PUBLICATION_DELAY_H,
    build_features,
    issue_times,
    lead_days_for,
)

RNG = np.random.default_rng(3)
IDX = pd.date_range("2024-03-04", periods=24 * 60, freq="h", tz="UTC")
DAYS = issue_times(date(2024, 4, 10), date(2024, 4, 12))


@pytest.fixture
def demand() -> pd.Series:
    return pd.Series(50_000 + RNG.normal(0, 3_000, len(IDX)), index=IDX)


@pytest.fixture
def weather() -> pd.DataFrame:
    cols = pd.MultiIndex.from_product([WEATHER_COLS, [1, 2, 3, 4]])
    return pd.DataFrame(RNG.normal(20, 5, (len(IDX), len(cols))), index=IDX, columns=cols)


@pytest.mark.leakage
@pytest.mark.parametrize("horizon", range(1, 73))
def test_weather_lead_was_public_at_issue_time(horizon: int) -> None:
    made_hours_before_target = lead_days_for(horizon) * 24
    assert made_hours_before_target - WEATHER_PUBLICATION_DELAY_H >= horizon


@pytest.mark.leakage
def test_future_demand_and_unpublished_weather_cannot_change_features(
    demand: pd.Series, weather: pd.DataFrame
) -> None:
    issue = DAYS[:1]
    before = build_features(demand, weather, issue)
    cutoff = before["cutoff"].iloc[0]
    t0 = pd.Timestamp(issue[0])

    future = demand.copy()
    future[future.index > cutoff] = -1e9
    unpublished = weather.copy()
    for lead in (1, 2, 3, 4):
        public_at = unpublished.index - pd.Timedelta(hours=24 * lead - WEATHER_PUBLICATION_DELAY_H)
        hidden = public_at > t0
        for col in WEATHER_COLS:
            unpublished.loc[hidden, (col, lead)] = -1e9

    after = build_features(future, unpublished, issue)
    pd.testing.assert_frame_equal(before[FEATURES], after[FEATURES])
    pd.testing.assert_series_equal(before["level_mw"], after["level_mw"])


@pytest.mark.leakage
def test_the_leakage_test_can_fail(demand: pd.Series, weather: pd.DataFrame) -> None:
    """Changing data from before the cutoff must change the features, or the test above is blind."""
    before = build_features(demand, weather, DAYS[:1])
    after = build_features(demand * 1.01 + RNG.normal(0, 99, len(demand)), weather, DAYS[:1])
    assert not before["lag_day_ratio"].equals(after["lag_day_ratio"])


def test_one_row_per_issue_and_horizon(demand: pd.Series, weather: pd.DataFrame) -> None:
    table = build_features(demand, weather, DAYS)
    assert len(table) == 3 * 72
    assert not table.duplicated(["issued_at", "target_at"]).any()
    assert (
        ((table["target_at"] - table["issued_at"]) / timedelta(hours=1))
        .eq(table["horizon_h"])
        .all()
    )


def test_issue_time_follows_daylight_saving() -> None:
    winter, summer = (
        issue_times(date(2024, 1, 5), date(2024, 1, 5)),
        issue_times(date(2024, 7, 5), date(2024, 7, 5)),
    )
    assert winter[0].hour == 15
    assert summer[0].hour == 14
