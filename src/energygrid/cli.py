"""Command-line entry point: `energygrid --help`."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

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


DATA = typer.Option(Path("data"), help="Folder that holds raw/ and processed/.")


@ingest_app.command("grid")
def ingest_grid(data_dir: Path = DATA, start: str = "2024-01-01") -> None:
    """Hourly demand, generation and ERCOT's own forecast from EIA's public files (no key)."""
    from energygrid.datasets import build_grid

    r = get_region(get_settings().default_region)
    df = build_grid(data_dir, r.eia_respondent, date.fromisoformat(start), datetime.now(UTC).date())
    typer.echo(f"{len(df):,} hours, last = {df.index.max()}")


@ingest_app.command("weather-forecasts")
def ingest_weather_forecasts(data_dir: Path = DATA, start: str = "2024-03-04") -> None:
    """Weather forecasts as they were issued 1-4 days ahead, for 8 Texas cities."""
    from energygrid.datasets import build_weather

    end = datetime.now(UTC).date() + timedelta(days=3)
    df = build_weather(data_dir, date.fromisoformat(start), end)
    typer.echo(f"{len(df):,} rows, last valid hour = {df['valid_at'].max()}")


@app.command()
def backtest(data_dir: Path = DATA, out: Path = Path("reports/metrics.json")) -> None:
    """Refit monthly, score validation and test periods, and write the results file."""
    from energygrid.pipeline import run_backtest, write_report

    run_backtest(data_dir)
    result = write_report(data_dir, out)
    for period in ("validation", "test"):
        typer.echo(f"{period}: {result[period]['all_horizons']}")


@app.command("predict")
def predict_command(data_dir: Path = DATA) -> None:
    """Forecast the next 72 hours from the latest 09:00 Texas issue time."""
    from energygrid.pipeline import live_forecast
    from energygrid.timeutils import issue_time_utc

    s = get_settings()
    tz = get_region(s.default_region).timezone
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo(tz)).date()
    issue = issue_time_utc(today, s.issue_hour_local, tz)
    if issue > now:
        issue = issue_time_utc(today - timedelta(days=1), s.issue_hour_local, tz)
    df = live_forecast(data_dir, issue)
    peak = df.sort_values("predicted_mw").iloc[-1]
    typer.echo(f"issued {issue}: peak {peak['predicted_mw']:,.0f} MW at {peak['target_at']}")


@app.command()
def detect(data_dir: Path = DATA) -> None:
    """Score every hour against the next-day forecast and store the unusual ones."""
    from energygrid.pipeline import run_detection

    typer.echo(f"{len(run_detection(data_dir))} unusual hours stored")


@app.command("load-warehouse")
def load_warehouse(data_dir: Path = DATA, migrations: Path = Path("migrations")) -> None:
    """Replace the raw PostgreSQL tables with the processed files."""
    from energygrid.warehouse import frames, load

    url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")
    for name, rows in load(url, frames(data_dir), migrations).items():
        typer.echo(f"raw.{name}: {rows:,} rows")


@app.command()
def dashboard(
    data_dir: Path = DATA,
    metrics: Path = Path("reports/metrics.json"),
    out: Path = Path("docs/data/dashboard.json"),
) -> None:
    """Write the data file behind docs/index.html and the API."""
    import json

    from energygrid.dashboard import build

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build(data_dir, metrics), separators=(",", ":")), encoding="utf-8")
    typer.echo(f"{out}: {out.stat().st_size / 1024:.0f} KB")


@app.command()
def refresh(data_dir: Path = DATA) -> None:
    """Newest data, a new 72-hour forecast and an updated dashboard file (about 2 minutes)."""
    ingest_grid(data_dir, "2024-01-01")
    ingest_weather_forecasts(data_dir, "2024-03-04")
    predict_command(data_dir)
    dashboard(data_dir, Path("reports/metrics.json"), Path("docs/data/dashboard.json"))


if __name__ == "__main__":
    app()
