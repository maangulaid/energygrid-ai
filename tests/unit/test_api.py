from __future__ import annotations

from fastapi.testclient import TestClient

from energygrid.api.main import app

client = TestClient(app)


def test_health() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_regions() -> None:
    r = client.get("/v1/regions")
    assert r.status_code == 200
    assert r.json()[0]["eia_respondent"] == "ERCO"


def test_unknown_region_404() -> None:
    assert client.get("/v1/regions/NOPE").status_code == 404


def test_latest_forecast_has_72_hours_inside_its_own_range() -> None:
    body = client.get("/v1/forecasts/latest").json()
    assert len(body["hours"]) == 72
    assert all(h["lower_mw"] <= h["predicted_mw"] <= h["upper_mw"] for h in body["hours"])


def test_accuracy_reports_the_operator_even_though_it_wins() -> None:
    table = client.get("/v1/accuracy").json()["test"]["next_day_vs_operator"]
    assert table["ercot_day_ahead"]["mae_mw"] < table["xgboost"]["mae_mw"]


def test_unusual_hours_all_pass_the_threshold() -> None:
    rows = client.get("/v1/unusual-hours").json()
    assert rows
    assert all(abs(r["score"]) >= 5 for r in rows)
