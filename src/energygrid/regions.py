"""Static registry of supported balancing authorities and weather load centres.

EIA-930 codes and conventions are flagged [VERIFY-M1] in docs/MASTER_PLAN.md and must be
confirmed against live source metadata before downstream code depends on them.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Region:
    region_id: str
    name: str
    eia_respondent: str
    eia_region: str
    timezone: str


@dataclass(frozen=True)
class WeatherLocation:
    location_id: str
    name: str
    lat: float
    lon: float
    region_id: str


REGIONS: dict[str, Region] = {
    "ERCO": Region(
        region_id="ERCO",
        name="Electric Reliability Council of Texas (ERCOT)",
        eia_respondent="ERCO",
        eia_region="TEX",
        timezone="America/Chicago",
    ),
}

# Major ERCOT load centres. Population weights are deliberately NOT hard-coded here:
# they come from dbt/energygrid/seeds/weather_locations.csv with a documented source.
WEATHER_LOCATIONS: tuple[WeatherLocation, ...] = (
    WeatherLocation("hou", "Houston", 29.7604, -95.3698, "ERCO"),
    WeatherLocation("dal", "Dallas", 32.7767, -96.7970, "ERCO"),
    WeatherLocation("ftw", "Fort Worth", 32.7555, -97.3308, "ERCO"),
    WeatherLocation("sat", "San Antonio", 29.4241, -98.4936, "ERCO"),
    WeatherLocation("aus", "Austin", 30.2672, -97.7431, "ERCO"),
    WeatherLocation("crp", "Corpus Christi", 27.8006, -97.3964, "ERCO"),
    WeatherLocation("maf", "Midland", 31.9973, -102.0779, "ERCO"),
    WeatherLocation("lbb", "Lubbock", 33.5779, -101.8552, "ERCO"),
)


def get_region(region_id: str) -> Region:
    try:
        return REGIONS[region_id.upper()]
    except KeyError as exc:
        raise KeyError(f"Unknown region '{region_id}'. Known: {sorted(REGIONS)}") from exc
