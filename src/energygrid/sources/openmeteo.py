"""Open-Meteo clients: observed (archive) and as-issued historical forecasts.

Coverage start dates, lead times and licence terms are [VERIFY-M1] items (ADR-0002).
Observed weather is valid for *retrospective* experiments only; production-faithful
features must use forecasts issued at or before the forecast issue time.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
import pandas as pd

from energygrid.sources.http import get_json

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
HISTORICAL_FORECAST_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"

# Previous-runs variables and lead times. "previous_dayN" is the value forecast N*24 h before
# the valid hour. One weather model is pinned on purpose: the default "best match" uses a
# different model at 1 day than at 2-4 days, which adds a jump of about 1.7 degC between leads.
# ECMWF IFS 0.25 is complete from 2024-03-04 (checked 2026-12-28).
PREVIOUS_RUNS_MODEL = "ecmwf_ifs025"
LEAD_VARS = {"temperature_2m": "temp_c", "dew_point_2m": "dew_c", "wind_speed_10m": "wind_mps"}
LEAD_DAYS = (1, 2, 3, 4)

HOURLY_VARS = ("temperature_2m", "relative_humidity_2m", "dew_point_2m", "wind_speed_10m")


class OpenMeteoClient:
    def __init__(self, client: httpx.Client | None = None, max_attempts: int = 5) -> None:
        self._client = client or httpx.Client(timeout=60.0)
        self._max_attempts = max_attempts

    def _hourly(self, url: str, lat: float, lon: float, extra: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "hourly": ",".join(HOURLY_VARS),
            "timezone": "UTC",
            "wind_speed_unit": "ms",
            **extra,
        }
        return get_json(self._client, url, params, self._max_attempts)

    def observed(self, lat: float, lon: float, start: date, end: date) -> dict[str, Any]:
        return self._hourly(
            ARCHIVE_URL, lat, lon, {"start_date": start.isoformat(), "end_date": end.isoformat()}
        )

    def historical_forecast(self, lat: float, lon: float, start: date, end: date) -> dict[str, Any]:
        return self._hourly(
            HISTORICAL_FORECAST_URL,
            lat,
            lon,
            {"start_date": start.isoformat(), "end_date": end.isoformat()},
        )

    def previous_runs(self, lat: float, lon: float, start: date, end: date) -> dict[str, Any]:
        """Forecasts as they were issued 1-4 days before each valid hour."""
        names = [f"{v}_previous_day{d}" for v in LEAD_VARS for d in LEAD_DAYS]
        params: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "hourly": ",".join(names),
            "models": PREVIOUS_RUNS_MODEL,
            "timezone": "UTC",
            "wind_speed_unit": "ms",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        return get_json(self._client, PREVIOUS_RUNS_URL, params, self._max_attempts)

    def forecast(self, lat: float, lon: float, days: int = 4) -> dict[str, Any]:
        return self._hourly(FORECAST_URL, lat, lon, {"forecast_days": days})


def hourly_payload_to_frame(payload: dict[str, Any], location_id: str) -> pd.DataFrame:
    hourly = payload.get("hourly") or {}
    times = hourly.get("time", [])
    df = pd.DataFrame(
        {
            "location_id": location_id,
            "timestamp_utc": pd.to_datetime(times, utc=True),
            "temperature_c": hourly.get("temperature_2m", [None] * len(times)),
            "humidity_pct": hourly.get("relative_humidity_2m", [None] * len(times)),
            "dewpoint_c": hourly.get("dew_point_2m", [None] * len(times)),
            "wind_mps": hourly.get("wind_speed_10m", [None] * len(times)),
        }
    )
    return df


def previous_runs_to_frame(payload: dict[str, Any], location_id: str) -> pd.DataFrame:
    """Long frame: one row per valid hour and lead day."""
    hourly = payload["hourly"]
    valid = pd.to_datetime(hourly["time"], utc=True)
    frames = [
        pd.DataFrame(
            {
                "location_id": location_id,
                "valid_at": valid,
                "lead_days": d,
                **{
                    col: pd.to_numeric(pd.Series(hourly[f"{var}_previous_day{d}"]), errors="coerce")
                    for var, col in LEAD_VARS.items()
                },
            }
        )
        for d in LEAD_DAYS
    ]
    return pd.concat(frames, ignore_index=True)
