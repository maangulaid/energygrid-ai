"""Command-line entry point: `energygrid --help`."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import typer

from energygrid import __version__
from energygrid.config import get_settings
from energygrid.ingest.raw_store import RawStore
from energygrid.log import configure_logging, get_logger
from energygrid.regions import WEATHER_LOCATIONS, get_region

app = typer.Typer(help="EnergyGrid AI pipeline commands.", no_args_is_help=True)
ingest_app = typer.Typer(help="Ingest source data into the raw zone.", no_args_is_help=True)
app.add_typer(ingest_app, name="ingest")


@app.command()
def info() -> None:
    """Show version and effective (non-secret) configuration."""
    s = get_settings()
    typer.echo(f"energygrid {__version__}")
    typer.echo(f"default region : {s.default_region}")
    typer.echo(f"raw dir        : {s.raw_dir}")
    typer.echo(f"issue hour     : {s.issue_hour_local:02d}:00 local")
    typer.echo(f"EIA key set    : {s.eia_api_key is not None}")


@ingest_app.command("eia-sample")
def eia_sample(
    days: int = typer.Option(7, min=1, max=60),
    region: str | None = typer.Option(None),
) -> None:
    """Fetch recent EIA-930 region data for one balancing authority into the raw zone."""
    from energygrid.sources.eia import EIAClient

    s = get_settings()
    configure_logging(s.log_level)
    log = get_logger("ingest.eia")
    if s.eia_api_key is None:
        raise typer.BadParameter("EIA_API_KEY is not set (see .env.example)")
    r = get_region(region or s.default_region)
    end = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    store = RawStore(s.raw_dir)
    client = EIAClient(s.eia_api_key.get_secret_value(), max_attempts=s.http_max_retries)
    total = 0
    for page in client.region_data(r.eia_respondent, start, end):
        entry = store.write("eia", page.route, page.raw, page.params, len(page.rows))
        total += len(page.rows)
        log.info("page_stored", path=entry.path, rows=len(page.rows), total=page.total)
    typer.echo(f"Stored {total} rows for {r.region_id} in {s.raw_dir}")


@ingest_app.command("weather-sample")
def weather_sample(days: int = typer.Option(7, min=1, max=60)) -> None:
    """Fetch observed hourly weather for each ERCOT load centre into the raw zone."""
    from energygrid.sources.openmeteo import OpenMeteoClient

    s = get_settings()
    configure_logging(s.log_level)
    log = get_logger("ingest.weather")
    store = RawStore(s.raw_dir)
    client = OpenMeteoClient(max_attempts=s.http_max_retries)
    end = datetime.now(UTC).date() - timedelta(days=2)  # archive lags real time
    start = end - timedelta(days=days)
    for loc in WEATHER_LOCATIONS:
        payload = client.observed(loc.lat, loc.lon, start, end)
        rows = len(payload.get("hourly", {}).get("time", []))
        params = {"location_id": loc.location_id, "start": str(start), "end": str(end)}
        entry = store.write("open_meteo", "archive", payload, params, rows)
        log.info("weather_stored", location=loc.location_id, rows=rows, path=entry.path)
    typer.echo(f"Stored observed weather for {len(WEATHER_LOCATIONS)} locations")


if __name__ == "__main__":
    app()
