"""Read-only HTTP API over the published results. Nothing is trained or computed per request."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from energygrid import __version__
from energygrid.config import get_settings
from energygrid.regions import REGIONS

app = FastAPI(
    title="EnergyGrid AI API",
    version=__version__,
    description=(
        "Decision-support API for electricity demand forecasts built on public EIA data. "
        "Not a grid control system."
    ),
)


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    version: str


class RegionOut(BaseModel):
    region_id: str
    name: str
    eia_respondent: str
    eia_region: str
    timezone: str


@app.get("/health", response_model=Health, tags=["ops"])
def health() -> Health:
    return Health(status="ok", version=__version__)


@app.get("/v1/regions", response_model=list[RegionOut], tags=["metadata"])
def list_regions() -> list[RegionOut]:
    return [RegionOut(**r.__dict__) for r in REGIONS.values()]


@app.get("/v1/regions/{region_id}", response_model=RegionOut, tags=["metadata"])
def get_region(region_id: str) -> RegionOut:
    region = REGIONS.get(region_id.upper())
    if region is None:
        raise HTTPException(status_code=404, detail=f"Unknown region '{region_id}'")
    return RegionOut(**region.__dict__)


class ForecastHour(BaseModel):
    target_at: str
    predicted_mw: int
    lower_mw: int | None
    upper_mw: int | None


class LatestForecast(BaseModel):
    region_id: str
    issued_at: str
    data_through: str
    interval_level: float = 0.8
    hours: list[ForecastHour]


@lru_cache(maxsize=1)
def published() -> dict[str, Any]:
    path = get_settings().published_file
    if not path.exists():
        raise HTTPException(status_code=503, detail="No results published yet: run the pipeline")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


@app.get("/v1/forecasts/latest", response_model=LatestForecast, tags=["forecasts"])
def latest_forecast() -> LatestForecast:
    """The newest 72-hour forecast. Times are UTC and mark the start of each hour."""
    d = published()
    f = d["forecast"]
    hours = [
        ForecastHour(target_at=t, predicted_mw=m, lower_mw=lo, upper_mw=hi)
        for t, m, lo, hi in zip(f["t"], f["model"], f["lo"], f["hi"], strict=True)
    ]
    return LatestForecast(
        region_id="ERCO", issued_at=d["issued_at"], data_through=d["data_through"], hours=hours
    )


@app.get("/v1/accuracy", tags=["forecasts"])
def accuracy() -> dict[str, Any]:
    """Validation (2025) and test (2026) results for every model and ERCOT's own forecast."""
    metrics: dict[str, Any] = published()["metrics"]
    return metrics


@app.get("/v1/unusual-hours", tags=["anomalies"])
def unusual_hours() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = published()["unusual"]
    return rows
