# Data card

> Living document. Every `[VERIFY-M1]` item is answered here with the date checked.

## Sources
| Source | Dataset / route | Grain | Units | Licence | Verified |
|---|---|---|---|---|---|
| EIA Open Data API v2 | `electricity/rto/region-data` (D, DF, NG, TI) | hourly, UTC, hour-ending labels | MWh (= average MW over the hour) | US public domain | ☐ |
| EIA Open Data API v2 | `electricity/rto/fuel-type-data` | hourly | MWh | US public domain | ☐ |
| Open-Meteo | archive (observed/reanalysis) | hourly | °C, %, m/s | CC BY 4.0 | ☐ |
| Open-Meteo | historical forecast (as issued) | hourly | °C, %, m/s | CC BY 4.0 | ☐ |

## Coverage and gaps
_To be filled after the M2 backfill: first/last timestamp per series, missing hours, flagged hours._

## Reporting lag and revisions
_To be measured in M2 from `source_updated_at` history: p50 / p90 lag, share of hours revised, typical revision size._

## Known events
- **Winter Storm Uri (Feb 2021):** observed demand suppressed by load shedding; flagged
  `quality_flag = 'load_shed_event'` and ablated in training.

## Weather → region mapping
Population-weighted average of ERCOT load centres (`dbt/energygrid/seeds/weather_locations.csv`).
Weights and their source are versioned there.
