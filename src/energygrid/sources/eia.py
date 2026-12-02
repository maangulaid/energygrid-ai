"""Client for the EIA Open Data API v2, EIA-930 hourly grid monitor routes.

Route names, facet values and page size are [VERIFY-M1] items: confirm in
notebooks/01_source_exploration.py and record in docs/data_card.md.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
import pandas as pd

from energygrid.sources.http import SourceError, get_json
from energygrid.timeutils import format_eia_period, parse_eia_period

BASE_URL = "https://api.eia.gov/v2"
PAGE_SIZE = 5000  # [VERIFY-M1] documented maximum rows per request

REGION_DATA = "electricity/rto/region-data"
FUEL_TYPE_DATA = "electricity/rto/fuel-type-data"
INTERCHANGE_DATA = "electricity/rto/interchange-data"

# EIA-930 region-data types: D=demand, DF=day-ahead demand forecast, NG=net generation,
# TI=total interchange.
REGION_DATA_TYPES = ("D", "DF", "NG", "TI")


@dataclass(frozen=True)
class EIAPage:
    route: str
    params: list[tuple[str, Any]]
    total: int
    rows: list[dict[str, Any]]
    raw: dict[str, Any]


class EIAClient:
    def __init__(
        self,
        api_key: str,
        client: httpx.Client | None = None,
        base_url: str = BASE_URL,
        max_attempts: int = 5,
    ) -> None:
        if not api_key:
            raise ValueError("EIA API key is required (set EIA_API_KEY in .env)")
        self._api_key = api_key
        self._client = client or httpx.Client(timeout=60.0)
        self._base_url = base_url.rstrip("/")
        self._max_attempts = max_attempts

    def _params(
        self,
        facets: dict[str, Sequence[str]],
        start: datetime,
        end: datetime,
        offset: int,
    ) -> list[tuple[str, Any]]:
        params: list[tuple[str, Any]] = [
            ("api_key", self._api_key),
            ("frequency", "hourly"),
            ("data[0]", "value"),
            ("start", format_eia_period(start)),
            ("end", format_eia_period(end)),
            ("sort[0][column]", "period"),
            ("sort[0][direction]", "asc"),
            ("offset", offset),
            ("length", PAGE_SIZE),
        ]
        for name, values in facets.items():
            params.extend((f"facets[{name}][]", v) for v in values)
        return params

    def iter_pages(
        self,
        route: str,
        facets: dict[str, Sequence[str]],
        start: datetime,
        end: datetime,
    ) -> Iterator[EIAPage]:
        """Yield every page for the query; EIA paginates with offset/length."""
        offset = 0
        url = f"{self._base_url}/{route}/data/"
        while True:
            params = self._params(facets, start, end, offset)
            payload = get_json(self._client, url, params, self._max_attempts)
            response = payload.get("response")
            if not isinstance(response, dict) or "data" not in response:
                raise SourceError(f"Unexpected EIA payload shape for route {route}")
            rows: list[dict[str, Any]] = response["data"]
            total = int(response.get("total", len(rows)))
            safe_params = [(k, v) for k, v in params if k != "api_key"]
            yield EIAPage(route=route, params=safe_params, total=total, rows=rows, raw=payload)
            offset += len(rows)
            if not rows or offset >= total:
                break

    def region_data(
        self,
        respondent: str,
        start: datetime,
        end: datetime,
        types: Sequence[str] = REGION_DATA_TYPES,
    ) -> Iterator[EIAPage]:
        return self.iter_pages(
            REGION_DATA, {"respondent": [respondent], "type": list(types)}, start, end
        )

    def fuel_type_data(self, respondent: str, start: datetime, end: datetime) -> Iterator[EIAPage]:
        return self.iter_pages(FUEL_TYPE_DATA, {"respondent": [respondent]}, start, end)


def region_rows_to_frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Normalise EIA region-data rows to a typed long frame (hour-beginning UTC)."""
    cols = ["respondent", "timestamp_utc", "type", "value", "value_units"]
    if not rows:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows)
    out = pd.DataFrame(
        {
            "respondent": df["respondent"].astype(str),
            "timestamp_utc": pd.to_datetime([parse_eia_period(p) for p in df["period"]], utc=True),
            "type": df["type"].astype(str),
            "value": pd.to_numeric(df["value"], errors="coerce"),
            "value_units": df.get("value-units", pd.Series([None] * len(df))).astype("string"),
        }
    )
    return out[cols]
