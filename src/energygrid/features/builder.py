"""Leakage-safe feature table: one row per (issue time, target hour).

Everything here is knowable at the issue time T:
- demand up to the data cutoff C(T), see features/asof.py;
- weather forecasts that had already been published at T (see `lead_days_for`);
- the calendar.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from energygrid.features.asof import data_cutoff
from energygrid.features.calendar import calendar_features
from energygrid.timeutils import issue_time_utc

HORIZONS = np.arange(1, 73)
# Conservative: at 09:00 local we only use demand up to 23:00 the evening before.
REPORTING_LAG = timedelta(hours=9)
# A weather model run is published some hours after it starts. We allow 6 h.
WEATHER_PUBLICATION_DELAY_H = 6

WEATHER_COLS = ["temp_c", "dew_c", "wind_mps", "temp_hou", "temp_dal", "temp_sat", "temp_maf"]
FEATURES = [
    "horizon_h",
    "hour_local",
    "dow_local",
    "is_weekend",
    "is_holiday",
    "doy_sin",
    "doy_cos",
    "temp_c",
    "dew_c",
    "wind_mps",
    "temp_hou",
    "temp_dal",
    "temp_sat",
    "temp_maf",
    "cooling_deg",
    "heating_deg",
    "temp_mean_24h",
    "lag_day_ratio",
    "lag_week_ratio",
    "same_hour_mean_ratio",
    "last_day_ratio",
    "temp_change_day",
    "temp_change_week",
    "lag_day_dow",
    "lag_day_holiday",
    "lag_week_holiday",
]


def lead_days_for(horizon_h: int) -> int:
    """Smallest N such that a forecast made N*24 h before the target was public at issue time."""
    return int(np.ceil((horizon_h + WEATHER_PUBLICATION_DELAY_H) / 24))


def issue_times(
    start: date, end: date, hour_local: int = 9, tz: str = "America/Chicago"
) -> list[datetime]:
    """One issue per local calendar day, inclusive of both ends."""
    return [issue_time_utc(d.date(), hour_local, tz) for d in pd.date_range(start, end, freq="D")]


def weather_by_lead(regional: pd.DataFrame) -> dict[int, pd.DataFrame]:
    """Per lead day: hourly weather plus the trailing 24 h mean temperature at the same lead."""
    out: dict[int, pd.DataFrame] = {}
    for lead in sorted(set(regional.columns.get_level_values(1))):
        w = regional.xs(lead, axis=1, level=1)[WEATHER_COLS].asfreq("h")
        # Heat builds up in buildings, so yesterday's warmth matters too.
        out[int(lead)] = w.assign(temp_mean_24h=w["temp_c"].rolling(24).mean())
    return out


def build_features(
    demand: pd.Series,
    regional_weather: pd.DataFrame,
    issues: Sequence[datetime],
    tz: str = "America/Chicago",
    lag: timedelta = REPORTING_LAG,
) -> pd.DataFrame:
    """Feature table for every issue and horizon. `actual_mw` is the label, never an input."""
    demand = demand.asfreq("h")
    weather = weather_by_lead(regional_weather)
    leads = np.array([lead_days_for(int(h)) for h in HORIZONS])
    frames = []
    for issue in issues:
        t0 = pd.Timestamp(issue).floor("h")
        cutoff = pd.Timestamp(data_cutoff(issue, lag))
        visible = demand.loc[cutoff - pd.Timedelta(days=28) : cutoff]
        level = visible.iloc[-168:].mean()  # recent demand level; every ratio is relative to it
        targets = pd.DatetimeIndex(t0 + pd.to_timedelta(HORIZONS, unit="h"))
        ahead = ((targets - cutoff) / pd.Timedelta(hours=1)).to_numpy()
        src_day = targets - pd.to_timedelta(np.ceil(ahead / 24) * 24, unit="h")
        src_week = targets - pd.to_timedelta(np.ceil(ahead / 168) * 168, unit="h")
        same_hour = np.mean(
            [visible.reindex(src_day - pd.Timedelta(days=int(k))).to_numpy() for k in range(7)],
            axis=0,
        )
        block = pd.DataFrame(
            {
                "issued_at": t0,
                "target_at": targets,
                "horizon_h": HORIZONS,
                "cutoff": cutoff,
                "level_mw": level,
                "lag_day_at": src_day,
                "lag_week_at": src_week,
                "naive_day_mw": visible.reindex(src_day).to_numpy(),
                "naive_week_mw": visible.reindex(src_week).to_numpy(),
                "same_hour_mean_ratio": same_hour / level,
                "last_day_ratio": visible.iloc[-24:].mean() / level,
            }
        )
        wx = np.full((len(targets), len(WEATHER_COLS) + 1), np.nan)
        for lead in np.unique(leads):
            m = leads == lead
            wx[m] = weather[int(lead)].reindex(targets[m]).to_numpy()
        block[[*WEATHER_COLS, "temp_mean_24h"]] = wx
        # Weather at the lag hours: the one-day-ahead forecast for those (already past) hours.
        past = weather[1]["temp_c"].where(weather[1].index <= t0)
        block["temp_change_day"] = block["temp_c"].to_numpy() - past.reindex(src_day).to_numpy()
        block["temp_change_week"] = block["temp_c"].to_numpy() - past.reindex(src_week).to_numpy()
        frames.append(block)
    out = pd.concat(frames, ignore_index=True)
    out["lag_day_ratio"] = out["naive_day_mw"] / out["level_mw"]
    out["lag_week_ratio"] = out["naive_week_mw"] / out["level_mw"]
    out["cooling_deg"] = (out["temp_c"] - 18.0).clip(lower=0)
    out["heating_deg"] = (18.0 - out["temp_c"]).clip(lower=0)
    cal = calendar_features(pd.DatetimeIndex(out["target_at"]), tz)
    for col in ["hour_local", "dow_local", "is_weekend", "is_holiday", "doy_sin", "doy_cos"]:
        out[col] = cal[col].to_numpy()
    # What kind of day the reference value came from: a Sunday is a poor guide to a Monday.
    lag_day = calendar_features(pd.DatetimeIndex(out["lag_day_at"]), tz)
    out["lag_day_dow"] = lag_day["dow_local"].to_numpy()
    out["lag_day_holiday"] = lag_day["is_holiday"].to_numpy()
    lag_week = calendar_features(pd.DatetimeIndex(out["lag_week_at"]), tz)
    out["lag_week_holiday"] = lag_week["is_holiday"].to_numpy()
    out["target_local_date"] = pd.DatetimeIndex(out["target_at"]).tz_convert(tz).date
    out["actual_mw"] = demand.reindex(pd.DatetimeIndex(out["target_at"])).to_numpy()
    return out
