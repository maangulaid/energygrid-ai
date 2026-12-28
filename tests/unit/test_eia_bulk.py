from __future__ import annotations

from datetime import date

import pandas as pd

from energygrid.sources.eia_bulk import UTC_END, filter_rows, periods, to_hourly


def test_periods_cover_year_boundary() -> None:
    assert periods(date(2024, 8, 1), date(2025, 2, 1)) == ["2024_Jul_Dec", "2025_Jan_Jun"]


def test_filter_rows_keeps_one_authority_and_handles_quotes_and_bom() -> None:
    lines = ['\ufeff"Balancing Authority","Demand (MW)"', 'ERCO,"51,000"', "ERCOX,1", "CISO,2"]
    rows = list(filter_rows(lines, "ERCO"))
    assert rows == [{"Balancing Authority": "ERCO", "Demand (MW)": "51,000"}]


def _raw(**extra: list[str | None]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            UTC_END: ["1/1/2024 7:00:00 AM", "1/1/2024 8:00:00 AM"],
            "Demand (MW) (Adjusted)": ["51,000", None],
            **extra,
        }
    )


def test_hour_ending_label_becomes_hour_beginning_utc() -> None:
    out = to_hourly(_raw())
    assert out.index[0] == pd.Timestamp("2024-01-01T06:00Z")
    assert out["demand_mw"].iloc[0] == 51_000


def test_missing_stays_missing_and_split_fuel_columns_are_added() -> None:
    out = to_hourly(
        _raw(
            **{
                "Net Generation (MW) from Solar without Integrated Battery Storage": ["100", None],
                "Net Generation (MW) from Solar with Integrated Battery Storage": ["20", None],
                "Net Generation (MW) from Solar with Integrated Battery Storage (Imputed)": [
                    "999",
                    None,
                ],
            }
        )
    )
    assert out["gen_solar_mw"].iloc[0] == 120
    assert pd.isna(out["gen_solar_mw"].iloc[1])
    assert pd.isna(out["demand_mw"].iloc[1])


def test_duplicate_hours_keep_latest_row() -> None:
    out = to_hourly(pd.concat([_raw(), _raw(**{"Demand (MW) (Adjusted)": ["52,000", "1"]})]))
    assert len(out) == 2
    assert out["demand_mw"].iloc[0] == 52_000
