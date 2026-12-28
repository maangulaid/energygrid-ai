.PHONY: help install up down logs lint format typecheck test cov api sample-eia sample-weather pipeline refresh warehouse warehouse-local site

PY ?= python

help:  ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

install:  ## Install package with dev extras (editable)
	$(PY) -m pip install -e ".[dev,db,dbt,local-db]"
	pre-commit install

up:  ## Start local services (Postgres, API)
	docker compose up -d --build

down:  ## Stop local services
	docker compose down

logs:  ## Tail service logs
	docker compose logs -f

lint:  ## Lint
	ruff check src tests

format:  ## Auto-format
	ruff format src tests && ruff check --fix src tests

typecheck:  ## Static type check
	mypy

test:  ## Run unit tests
	pytest -m "not integration"

cov:  ## Tests with coverage report
	pytest -m "not integration" --cov --cov-report=term-missing

api:  ## Run API locally with reload
	uvicorn energygrid.api.main:app --reload --port 8000

sample-eia:  ## Pull 7 days of ERCOT demand into the raw zone (needs EIA_API_KEY)
	energygrid ingest eia-sample --days 7

sample-weather:  ## Pull 7 days of observed weather for ERCOT load centres
	energygrid ingest weather-sample --days 7

pipeline:  ## Full run: download data, backtest, detect, forecast, dashboard
	energygrid ingest grid
	energygrid ingest weather-forecasts
	energygrid backtest
	energygrid detect
	energygrid predict
	energygrid dashboard

refresh:  ## Newest data and a new 72-hour forecast
	energygrid refresh

warehouse:  ## Load PostgreSQL (DATABASE_URL) and build the dbt models
	energygrid load-warehouse
	cd dbt/energygrid && dbt build --profiles-dir ci

warehouse-local:  ## Same, with a throwaway PostgreSQL and no Docker
	$(PY) scripts/local_warehouse.py

site:  ## Open the dashboard at http://localhost:8080
	$(PY) -m http.server 8080 --directory docs
