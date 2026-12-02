from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from energygrid.timeutils import (
    NaiveDatetimeError,
    ensure_utc,
    format_eia_period,
    hourly_spine,
    issue_time_utc,
    local_day_length_hours,
    parse_eia_period,
)

TZ = "America/Chicago"


def test_ensure_utc_rejects_naive() -> None:
    with pytest.raises(NaiveDatetimeError):
        ensure_utc(datetime(2024, 1, 1))  # noqa: DTZ001


def test_parse_eia_period_is_hour_beginning() -> None:
    # Hour-ending label 08:00 UTC covers 07:00-08:00 UTC.
    assert parse_eia_period("2024-03-10T08") == datetime(2024, 3, 10, 7, tzinfo=UTC)


@given(st.datetimes(min_value=datetime(2015, 1, 1), max_value=datetime(2035, 1, 1)))  # noqa: DTZ001
def test_eia_period_roundtrip(dt: datetime) -> None:
    hb = dt.replace(minute=0, second=0, microsecond=0, tzinfo=UTC)
    assert parse_eia_period(format_eia_period(hb)) == hb


@pytest.mark.parametrize(
    ("day", "hours"),
    [(date(2024, 3, 10), 23), (date(2024, 11, 3), 25), (date(2024, 7, 1), 24)],
)
def test_local_day_length_across_dst(day: date, hours: int) -> None:
    assert local_day_length_hours(day, TZ) == hours


def test_spine_has_no_gaps_or_duplicates_across_dst() -> None:
    start = datetime(2024, 3, 9, tzinfo=ZoneInfo(TZ))
    end = datetime(2024, 3, 12, tzinfo=ZoneInfo(TZ))
    spine = hourly_spine(start, end)
    assert spine.is_unique
    assert (spine[1:] - spine[:-1] == timedelta(hours=1)).all()
    assert len(spine) == 24 * 3 - 1  # one local hour skipped


def test_issue_time_respects_dst() -> None:
    assert issue_time_utc(date(2024, 1, 15), 9, TZ) == datetime(2024, 1, 15, 15, tzinfo=UTC)
    assert issue_time_utc(date(2024, 7, 15), 9, TZ) == datetime(2024, 7, 15, 14, tzinfo=UTC)
