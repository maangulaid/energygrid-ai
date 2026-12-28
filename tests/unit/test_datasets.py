from __future__ import annotations

from datetime import date

import pandas as pd

from energygrid.datasets import OVERLAP_DAYS, merge_weather, refetch_from


def _rows(first: str, hours: int, temp: float) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "location_id": "dal",
            "valid_at": pd.date_range(first, periods=hours, freq="h", tz="UTC"),
            "lead_days": 1,
            "temp_c": temp,
        }
    )


def test_refresh_only_refetches_the_overlap() -> None:
    saved = _rows("2026-12-01", 24 * 20, 5.0)  # through December 20
    assert OVERLAP_DAYS == 10
    assert refetch_from(saved, date(2026, 12, 25)) == date(2026, 12, 10)


def test_new_rows_replace_old_ones_and_history_is_kept() -> None:
    out = merge_weather(_rows("2026-12-01", 48, 5.0), _rows("2026-12-02", 48, 9.0))
    assert len(out) == 72
    assert out["temp_c"].tolist() == [5.0] * 24 + [9.0] * 48
