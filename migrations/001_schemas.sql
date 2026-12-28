-- EnergyGrid AI raw layer. Safe to run repeatedly. dbt builds everything downstream of `raw`.
-- Conventions: timestamptz in UTC marking the BEGINNING of the hour; power in MW.

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS ops;

CREATE TABLE IF NOT EXISTS raw.grid_hour (
    region_id                  text             NOT NULL,
    timestamp_utc              timestamptz      NOT NULL,
    demand_raw_mw              double precision,   -- as reported
    demand_imputed_mw          double precision,   -- filled in by EIA where the report was bad
    demand_mw                  double precision,   -- EIA's adjusted series, used everywhere
    eia_day_ahead_forecast_mw  double precision,
    generation_mw              double precision,
    interchange_mw             double precision,
    gen_coal_mw                double precision,
    gen_gas_mw                 double precision,
    gen_nuclear_mw             double precision,
    gen_hydro_mw               double precision,
    gen_solar_mw               double precision,
    gen_wind_mw                double precision,
    gen_battery_mw             double precision,   -- negative while charging
    PRIMARY KEY (region_id, timestamp_utc)
);

CREATE TABLE IF NOT EXISTS raw.weather_forecast_hour (
    location_id  text              NOT NULL,
    valid_at     timestamptz       NOT NULL,
    lead_days    smallint          NOT NULL CHECK (lead_days BETWEEN 1 AND 4),
    temp_c       double precision,
    dew_c        double precision,
    wind_mps     double precision,
    PRIMARY KEY (location_id, valid_at, lead_days)
);

CREATE TABLE IF NOT EXISTS raw.backtest_prediction (
    issued_at        timestamptz       NOT NULL,
    target_at        timestamptz       NOT NULL,
    horizon_h        smallint          NOT NULL CHECK (horizon_h BETWEEN 1 AND 72),
    is_next_day      boolean           NOT NULL,
    naive_day        double precision,
    naive_week       double precision,
    ridge            double precision,
    xgboost          double precision,
    ercot_day_ahead  double precision,
    lower_mw         double precision,
    upper_mw         double precision,
    PRIMARY KEY (issued_at, target_at),
    CHECK (target_at > issued_at)
);

CREATE TABLE IF NOT EXISTS raw.demand_anomaly (
    timestamp_utc  timestamptz       PRIMARY KEY,
    actual_mw      double precision  NOT NULL,
    expected_mw    double precision  NOT NULL,
    score          double precision  NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.load_run (
    id          bigserial    PRIMARY KEY,
    table_name  text         NOT NULL,
    row_count   integer      NOT NULL,
    loaded_at   timestamptz  NOT NULL DEFAULT now()
);
