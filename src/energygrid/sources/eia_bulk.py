"""EIA-930 six-month BALANCE files: the same hourly data as the API, with no key required.

The files hold every balancing authority (about 45 MB each). They are streamed line by line
and only the requested authority is kept, so nothing large is written to disk.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from datetime import date

import httpx
import pandas as pd

BULK_URL = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_{period}.csv"

# Source column -> warehouse column. Fuel columns are matched by prefix (see FUELS) because
# EIA split solar and wind into "with/without battery storage" columns in mid-2024.
CORE = {
    "Demand (MW)": "demand_raw_mw",
    "Demand (MW) (Imputed)": "demand_imputed_mw",
    "Demand (MW) (Adjusted)": "demand_mw",
    "Demand Forecast (MW)": "eia_day_ahead_forecast_mw",
    "Net Generation (MW) (Adjusted)": "generation_mw",
    "Total Interchange (MW) (Adjusted)": "interchange_mw",
}
FUELS = {
    "coal": "Coal",
    "gas": "Natural Gas",
    "nuclear": "Nuclear",
    "hydro": "Hydropower",
    "solar": "Solar",
    "wind": "Wind",
    "battery": "Battery Storage",
}
UTC_END = "UTC Time at End of Hour"


def periods(start: date, end: date) -> list[str]:
    """File labels that cover [start, end], for example ['2024_Jan_Jun', '2024_Jul_Dec']."""
    out: list[str] = []
    year, half = start.year, 0 if start.month <= 6 else 1
    while (year, half) <= (end.year, 0 if end.month <= 6 else 1):
        out.append(f"{year}_{('Jan_Jun', 'Jul_Dec')[half]}")
        year, half = (year, 1) if half == 0 else (year + 1, 0)
    return out


def filter_rows(lines: Iterable[str], respondent: str) -> Iterator[dict[str, str]]:
    """Yield rows for one authority. The authority code is always the first column."""
    it = iter(lines)
    header = next(csv.reader([next(it).lstrip("\ufeff")]))
    for line in it:
        if line.startswith((f"{respondent},", f'"{respondent}",')):
            yield dict(zip(header, next(csv.reader([line])), strict=False))


def fetch_period(period: str, respondent: str, client: httpx.Client | None = None) -> pd.DataFrame:
    """Stream one six-month file and return the raw rows for one authority."""
    own = client or httpx.Client(timeout=120.0, follow_redirects=True)
    with own.stream("GET", BULK_URL.format(period=period)) as resp:
        resp.raise_for_status()
        return pd.DataFrame(filter_rows(resp.iter_lines(), respondent))


def _num(raw: pd.DataFrame, col: str) -> pd.Series:
    if col not in raw:
        return pd.Series(float("nan"), index=raw.index)
    return pd.to_numeric(raw[col].astype("string").str.replace(",", ""), errors="coerce").astype(
        "float64"
    )


def to_hourly(raw: pd.DataFrame) -> pd.DataFrame:
    """Typed hourly frame indexed by hour-BEGINNING UTC, one row per hour, latest row wins."""
    ends = pd.to_datetime(raw[UTC_END], format="%m/%d/%Y %I:%M:%S %p", utc=True)
    out = pd.DataFrame({new: _num(raw, old) for old, new in CORE.items()})
    for name, label in FUELS.items():
        cols = [
            c
            for c in raw.columns
            if c.startswith(f"Net Generation (MW) from {label}")
            and "(MW) (" not in c
            and not c.endswith(("(Imputed)", "(Adjusted)"))
        ]
        # min_count keeps an all-missing hour missing instead of turning it into zero
        out[f"gen_{name}_mw"] = (
            pd.concat([_num(raw, c) for c in cols], axis=1).sum(axis=1, min_count=1)
            if cols
            else float("nan")
        )
    out.index = pd.DatetimeIndex(ends - pd.Timedelta(hours=1), name="timestamp_utc")
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out
