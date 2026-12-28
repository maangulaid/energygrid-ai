# ADR-0002: Use Open-Meteo as-issued historical forecasts for leakage-safe weather features

- Status: Accepted (verify in M1)
- Date: 2026-12-02

## Context
Using *observed* future weather in a demand forecast is look-ahead leakage: at issue time
only a weather *forecast* exists. The spec allows a calendar/lag-only model if historical
forecasts are unavailable.

## Decision
- Production-faithful features use Open-Meteo Historical Forecast / Previous Runs data
  (forecasts as they were issued) and the live Forecast API.
- Observed weather (Open-Meteo archive) is used only in experiments labelled *retrospective*.
- A calendar + lag model with no weather is always reported as the guaranteed-valid track.
- NOAA NCEI observations are a cross-check only.

## Verification (M1)
- [ ] Coverage start date and lead times of the historical forecast archive.
- [ ] Rate limits and licence (CC BY 4.0 attribution; non-commercial free tier).

## Consequences
The weather-model track may be evaluable on fewer years than the no-weather track; this is
documented rather than hidden.

## Update 2026-12-28
The previous-runs API is used, pinned to `ecmwf_ifs025`. The default "best match" mixes weather models
between lead times and adds a jump of about 1.7 degC. See the data card.
