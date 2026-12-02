-- EnergyGrid AI core schema (M1). Executed automatically by the postgres container on first start.
-- Conventions: timestamps are timestamptz in UTC marking the BEGINNING of the hour; power in MW.

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS marts;
CREATE SCHEMA IF NOT EXISTS ml;
CREATE SCHEMA IF NOT EXISTS ops;

-- Raw EIA region-data rows, exactly as received (one row per fetch per record).
CREATE TABLE IF NOT EXISTS raw.eia_region_data (
    respondent      text        NOT NULL,
    period          text        NOT NULL,      -- EIA label, hour-ending UTC [VERIFY-M1]
    type            text        NOT NULL,
    value           numeric,
    value_units     text,
    payload_sha256  text        NOT NULL,
    ingested_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS marts.dim_region (
    region_id       text PRIMARY KEY,
    name            text NOT NULL,
    eia_respondent  text NOT NULL,
    eia_region      text,
    timezone        text NOT NULL,
    source_code     text NOT NULL DEFAULT 'EIA-930',
    active          boolean NOT NULL DEFAULT true
);

INSERT INTO marts.dim_region (region_id, name, eia_respondent, eia_region, timezone)
VALUES ('ERCO', 'Electric Reliability Council of Texas (ERCOT)', 'ERCO', 'TEX', 'America/Chicago')
ON CONFLICT (region_id) DO NOTHING;

CREATE TABLE IF NOT EXISTS marts.fact_grid_hour (
    region_id                  text        NOT NULL REFERENCES marts.dim_region,
    timestamp_utc              timestamptz NOT NULL,
    demand_mw                  numeric,
    generation_mw              numeric,
    interchange_mw             numeric,
    eia_day_ahead_forecast_mw  numeric,
    source_updated_at          timestamptz NOT NULL,
    revision_count             integer     NOT NULL DEFAULT 0,
    quality_flag               text,
    PRIMARY KEY (region_id, timestamp_utc)
);

CREATE TABLE IF NOT EXISTS marts.fact_generation_hour (
    region_id          text        NOT NULL REFERENCES marts.dim_region,
    timestamp_utc      timestamptz NOT NULL,
    fuel_type          text        NOT NULL,
    generation_mw      numeric,
    source_updated_at  timestamptz NOT NULL,
    PRIMARY KEY (region_id, timestamp_utc, fuel_type)
);

CREATE TABLE IF NOT EXISTS marts.dim_weather_location (
    location_id     text PRIMARY KEY,
    name            text NOT NULL,
    lat             double precision NOT NULL,
    lon             double precision NOT NULL,
    region_id       text NOT NULL REFERENCES marts.dim_region,
    weight          double precision,
    weight_version  text
);

CREATE TABLE IF NOT EXISTS marts.fact_weather_hour (
    location_id    text        NOT NULL REFERENCES marts.dim_weather_location,
    timestamp_utc  timestamptz NOT NULL,
    temperature_c  double precision,
    humidity_pct   double precision,
    dewpoint_c     double precision,
    wind_mps       double precision,
    source         text        NOT NULL,
    PRIMARY KEY (location_id, timestamp_utc, source)
);

CREATE TABLE IF NOT EXISTS marts.fact_weather_forecast_hour (
    location_id    text        NOT NULL REFERENCES marts.dim_weather_location,
    issued_at      timestamptz NOT NULL,
    valid_at       timestamptz NOT NULL,
    temperature_c  double precision,
    humidity_pct   double precision,
    wind_mps       double precision,
    source         text        NOT NULL,
    PRIMARY KEY (location_id, issued_at, valid_at, source)
);

CREATE TABLE IF NOT EXISTS ml.forecast_run (
    run_id           uuid PRIMARY KEY,
    region_id        text        NOT NULL REFERENCES marts.dim_region,
    issued_at        timestamptz NOT NULL,
    data_cutoff_utc  timestamptz NOT NULL,
    model_name       text        NOT NULL,
    model_version    text        NOT NULL,
    mlflow_run_id    text,
    status           text        NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ml.forecast (
    region_id       text        NOT NULL REFERENCES marts.dim_region,
    issued_at       timestamptz NOT NULL,
    target_at       timestamptz NOT NULL,
    horizon_h       smallint    NOT NULL CHECK (horizon_h BETWEEN 1 AND 168),
    model_version   text        NOT NULL,
    predicted_mw    numeric     NOT NULL,
    lower_mw        numeric,
    upper_mw        numeric,
    interval_level  numeric,
    run_id          uuid        REFERENCES ml.forecast_run,
    PRIMARY KEY (region_id, issued_at, target_at, model_version),
    CHECK (target_at > issued_at)
);

CREATE TABLE IF NOT EXISTS ml.anomaly (
    region_id       text        NOT NULL REFERENCES marts.dim_region,
    timestamp_utc   timestamptz NOT NULL,
    score           double precision NOT NULL,
    method_version  text        NOT NULL,
    status          text        NOT NULL DEFAULT 'flagged'
                    CHECK (status IN ('flagged', 'reviewed', 'dismissed', 'confirmed_incident')),
    reason          text,
    expected_mw     numeric,
    actual_mw       numeric,
    PRIMARY KEY (region_id, timestamp_utc, method_version)
);

CREATE TABLE IF NOT EXISTS ops.ingestion_run (
    run_id            uuid PRIMARY KEY,
    source            text        NOT NULL,
    route             text,
    started_at        timestamptz NOT NULL,
    finished_at       timestamptz,
    row_count         integer,
    rows_quarantined  integer     NOT NULL DEFAULT 0,
    status            text        NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    watermark         timestamptz,
    error             text
);

CREATE TABLE IF NOT EXISTS ops.quarantine (
    id           bigserial PRIMARY KEY,
    source       text        NOT NULL,
    payload_ref  text        NOT NULL,
    row_json     jsonb       NOT NULL,
    rule         text        NOT NULL,
    detected_at  timestamptz NOT NULL DEFAULT now(),
    resolved_at  timestamptz
);
