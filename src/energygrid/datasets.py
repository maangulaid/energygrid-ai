"""Processed hourly datasets shared by training, the warehouse loader and the exports."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from energygrid.regions import WEATHER_LOCATIONS
from energygrid.sources import eia_bulk
from energygrid.sources.openmeteo import OpenMeteoClient, previous_runs_to_frame

OVERLAP_DAYS = 10
CITY_TEMPS = {"hou": "temp_hou", "dal": "temp_dal", "sat": "temp_sat", "maf": "temp_maf"}
WEIGHTS_CSV = Path("dbt/energygrid/seeds/weather_locations.csv")


def build_grid(data_dir: Path, respondent: str, start: date, end: date) -> pd.DataFrame:
    """Download (or reuse finished) six-month files, then write one tidy hourly table."""
    raw_dir = data_dir / "raw" / "eia_bulk"
    raw_dir.mkdir(parents=True, exist_ok=True)
    wanted = eia_bulk.periods(start, end)

    def load(period: str) -> pd.DataFrame:
        path = raw_dir / f"{respondent}_{period}.csv"
        if not path.exists() or period == wanted[-1]:  # the newest file still grows daily
            eia_bulk.fetch_period(period, respondent).to_csv(path, index=False)
        return pd.read_csv(path, dtype="string")

    with ThreadPoolExecutor(3) as pool:
        hourly = pd.concat([eia_bulk.to_hourly(f) for f in pool.map(load, wanted)])
    hourly = hourly[~hourly.index.duplicated(keep="last")].sort_index()
    # The newest file lists hours that have not been reported yet: drop only that tail.
    hourly = hourly.loc[: hourly["demand_mw"].last_valid_index()]
    out = data_dir / "processed"
    out.mkdir(parents=True, exist_ok=True)
    hourly.to_parquet(out / "grid.parquet")
    return hourly


def build_weather(data_dir: Path, start: date, end: date, pause_s: float = 2.0) -> pd.DataFrame:
    """As-issued forecasts for every load centre, one row per location, hour and lead.

    History does not change, so after the first run only the last days are downloaded again.
    """
    path = data_dir / "processed" / "weather.parquet"
    saved = pd.read_parquet(path) if path.exists() else None
    if saved is not None:
        start = max(start, refetch_from(saved, end))
    client = OpenMeteoClient()
    frames = []
    for loc in WEATHER_LOCATIONS:
        frames.append(
            previous_runs_to_frame(
                client.previous_runs(loc.lat, loc.lon, start, end), loc.location_id
            )
        )
        time.sleep(pause_s)  # stay well inside the free tier
    out = merge_weather(saved, pd.concat(frames, ignore_index=True))
    out.to_parquet(path)
    return out


def refetch_from(saved: pd.DataFrame, end: date) -> date:
    """Start OVERLAP_DAYS before the newest saved hour: late hours may have been incomplete."""
    newest: date = min(saved["valid_at"].max().date(), end)
    return newest - timedelta(days=OVERLAP_DAYS)


def merge_weather(saved: pd.DataFrame | None, new: pd.DataFrame) -> pd.DataFrame:
    """Add new rows to the saved ones. For the same place, hour and lead, the new row wins."""
    if saved is None:
        return new
    keys = ["location_id", "valid_at", "lead_days"]
    both = pd.concat([saved, new]).drop_duplicates(keys, keep="last")
    return both.sort_values(keys, ignore_index=True)


def region_weather(weather: pd.DataFrame, weights: pd.Series) -> pd.DataFrame:
    """Population-weighted regional forecast: columns are (variable, lead_days).

    An hour is missing if any city is missing, so the average never changes its mix silently.
    """
    cols = ["temp_c", "dew_c", "wind_mps"]
    w = weather["location_id"].map(weights)
    if w.isna().any():
        raise ValueError("weather location without a population weight")
    parts = (
        weather[cols]
        .mul(w, axis=0)
        .assign(valid_at=weather["valid_at"], lead_days=weather["lead_days"])
    )
    grouped = parts.groupby(["valid_at", "lead_days"])[cols]
    regional = grouped.sum(min_count=len(weights)).unstack("lead_days")
    # Texas is big: a front can cool Dallas while Houston stays hot, so keep some cities apart.
    city = weather[weather["location_id"].isin(CITY_TEMPS)].pivot(
        index="valid_at", columns=["location_id", "lead_days"], values="temp_c"
    )
    city.columns = pd.MultiIndex.from_tuples(
        [(CITY_TEMPS[key[0]], key[1]) for key in city.columns.to_list()]
    )
    return regional.join(city)


def load_weights(path: Path = WEIGHTS_CSV) -> pd.Series:
    return pd.read_csv(path).set_index("location_id")["weight"]
