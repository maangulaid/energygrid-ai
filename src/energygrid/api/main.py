"""Read-only HTTP API. v0.1 exposes health and region metadata; data endpoints land in M5."""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from energygrid import __version__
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
