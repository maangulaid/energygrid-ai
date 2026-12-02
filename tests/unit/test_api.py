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
