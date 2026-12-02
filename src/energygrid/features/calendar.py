"""Calendar features derived in the region's local time zone (always known in advance)."""

from __future__ import annotations

import holidays
import numpy as np
import pandas as pd


def calendar_features(index_utc: pd.DatetimeIndex, tz: str, subdiv: str = "TX") -> pd.DataFrame:
    if index_utc.tz is None:
        raise ValueError("index must be timezone-aware UTC")
    local = index_utc.tz_convert(tz)
    years = sorted(set(local.year))
    hol = holidays.country_holidays("US", subdiv=subdiv, years=years)
    hour = local.hour.to_numpy()
    dow = local.day_of_week.to_numpy()
    doy = local.day_of_year.to_numpy()
    df = pd.DataFrame(
        {
            "hour_local": hour,
            "dow_local": dow,
            "month_local": local.month.to_numpy(),
            "is_weekend": (dow >= 5).astype(int),
            "is_holiday": np.array([d in hol for d in local.date], dtype=int),
            "hour_sin": np.sin(2 * np.pi * hour / 24),
            "hour_cos": np.cos(2 * np.pi * hour / 24),
            "dow_sin": np.sin(2 * np.pi * dow / 7),
            "dow_cos": np.cos(2 * np.pi * dow / 7),
            "doy_sin": np.sin(2 * np.pi * doy / 365.25),
            "doy_cos": np.cos(2 * np.pi * doy / 365.25),
        },
        index=index_utc,
    )
    return df
