"""Issue-time-feasible baseline forecasters (spec §6: previous-day and previous-week)."""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from energygrid.features.asof import seasonal_lag
from energygrid.timeutils import ensure_utc


def forecast_targets(issue_time: datetime, horizon_hours: int) -> pd.DatetimeIndex:
    """Hour-beginning UTC targets T+1h ... T+horizon (T floored to the hour)."""
    start = pd.Timestamp(ensure_utc(issue_time)).floor("h") + pd.Timedelta(hours=1)
    return pd.date_range(start, periods=horizon_hours, freq="h", tz="UTC")


def seasonal_naive_day(
    demand: pd.Series, cutoff: datetime, issue_time: datetime, horizon_hours: int = 72
) -> pd.Series:
    """B1: same hour on the most recent *available* day."""
    targets = forecast_targets(issue_time, horizon_hours)
    return seasonal_lag(demand, cutoff, targets, period_hours=24).rename("seasonal_naive_day")


def seasonal_naive_week(
    demand: pd.Series, cutoff: datetime, issue_time: datetime, horizon_hours: int = 72
) -> pd.Series:
    """B2: same hour and weekday in the most recent *available* week."""
    targets = forecast_targets(issue_time, horizon_hours)
    return seasonal_lag(demand, cutoff, targets, period_hours=168).rename("seasonal_naive_week")
