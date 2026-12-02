from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
import respx

from energygrid.sources import eia as eia_mod
from energygrid.sources.eia import EIAClient, region_rows_to_frame
from energygrid.sources.http import SourceError

URL = f"{eia_mod.BASE_URL}/{eia_mod.REGION_DATA}/data/"
START = datetime(2024, 1, 1, tzinfo=UTC)
END = datetime(2024, 1, 2, tzinfo=UTC)


def _row(period: str, value: float) -> dict[str, object]:
    return {
        "period": period,
        "respondent": "ERCO",
        "type": "D",
        "value": value,
        "value-units": "megawatthours",
    }


@respx.mock
def test_paginates_until_total() -> None:
    route = respx.get(URL).mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "response": {
                        "total": "3",
                        "data": [_row("2024-01-01T01", 1), _row("2024-01-01T02", 2)],
                    }
                },
            ),
            httpx.Response(
                200, json={"response": {"total": "3", "data": [_row("2024-01-01T03", 3)]}}
            ),
        ]
    )
    pages = list(EIAClient("test-key").region_data("ERCO", START, END))
    assert route.call_count == 2
    assert sum(len(p.rows) for p in pages) == 3
    assert all(k != "api_key" for p in pages for k, _ in p.params)


@respx.mock
def test_retries_transient_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda _s: None)
    respx.get(URL).mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(429),
            httpx.Response(
                200, json={"response": {"total": 1, "data": [_row("2024-01-01T01", 1)]}}
            ),
        ]
    )
    pages = list(EIAClient("test-key").region_data("ERCO", START, END))
    assert len(pages) == 1


@respx.mock
def test_client_error_is_not_retried_and_hides_key() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(403))
    with pytest.raises(SourceError) as info:
        list(EIAClient("super-secret").region_data("ERCO", START, END))
    assert route.call_count == 1
    assert "super-secret" not in str(info.value)


def test_rows_to_frame_converts_to_hour_beginning_utc() -> None:
    df = region_rows_to_frame([_row("2024-01-01T01", 42_000)])
    assert df.loc[0, "timestamp_utc"] == datetime(2024, 1, 1, 0, tzinfo=UTC)
    assert df.loc[0, "value"] == 42_000
