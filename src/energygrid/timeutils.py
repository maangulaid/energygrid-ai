"""Timezone-safe time helpers.

Conventions (see ADR-0003):
- Every stored timestamp is timezone-aware UTC and marks the *beginning* of its hour.
- EIA-930 hourly periods are labelled hour-ending in UTC ([VERIFY-M1]); convert on ingest.
- Local time is derived only for features and display.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

HOUR = timedelta(hours=1)
EIA_PERIOD_IS_HOUR_ENDING = True  # [VERIFY-M1] confirm against EIA-930 documentation


class NaiveDatetimeError(ValueError):
    """Raised when a naive datetime reaches code that requires an explicit timezone."""


def ensure_utc(dt: datetime) -> datetime:
    """Return dt converted to UTC; refuse naive datetimes instead of guessing."""
    if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
        raise NaiveDatetimeError(f"Naive datetime not allowed: {dt!r}")
    return dt.astimezone(UTC)


def floor_hour(dt: datetime) -> datetime:
    return ensure_utc(dt).replace(minute=0, second=0, microsecond=0)


def parse_eia_period(period: str) -> datetime:
    """Parse an EIA UTC hourly period like '2024-03-10T08' into an hour-beginning UTC datetime."""
    parsed = datetime.strptime(period, "%Y-%m-%dT%H").replace(tzinfo=UTC)
    return parsed - HOUR if EIA_PERIOD_IS_HOUR_ENDING else parsed


def format_eia_period(hour_beginning_utc: datetime) -> str:
    """Inverse of parse_eia_period: build the EIA period string for an hour-beginning UTC time."""
    dt = floor_hour(hour_beginning_utc)
    if EIA_PERIOD_IS_HOUR_ENDING:
        dt = dt + HOUR
    return dt.strftime("%Y-%m-%dT%H")


def hourly_spine(start: datetime, end: datetime) -> pd.DatetimeIndex:
    """All hour-beginning UTC timestamps in [start, end); gap- and duplicate-free across DST."""
    s, e = floor_hour(start), floor_hour(end)
    if e < s:
        raise ValueError("end must not be before start")
    return pd.date_range(s, e, freq="h", inclusive="left", tz="UTC")


def to_local(ts: pd.DatetimeIndex | pd.Series, tz: str) -> pd.DatetimeIndex | pd.Series:
    """Convert tz-aware UTC timestamps to a local zone."""
    if isinstance(ts, pd.Series):
        converted: pd.Series = ts.dt.tz_convert(tz)
        return converted
    return ts.tz_convert(tz)


def local_day_length_hours(day: date, tz: str) -> int:
    """Number of hours in a local calendar day: 23 (spring forward), 24, or 25 (fall back)."""
    zone = ZoneInfo(tz)
    start = datetime.combine(day, time(0), tzinfo=zone).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=zone).astimezone(UTC)
    return int((end - start) / HOUR)


def issue_time_utc(local_day: date, hour_local: int, tz: str) -> datetime:
    """Forecast issue instant for a local calendar day and local hour, returned in UTC."""
    return datetime.combine(local_day, time(hour_local), tzinfo=ZoneInfo(tz)).astimezone(UTC)
