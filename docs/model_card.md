# Model card: Texas hourly demand forecast

- **Use:** learning and analysis. **Not for** grid operation, trading or safety decisions.
- **Model:** XGBoost, 700 trees, depth 6. One model covers all 72 hours, with hours ahead as an input.
- **Predicts:** demand divided by the average of the last 7 days, so it keeps up as Texas grows.
- **Inputs (26):** weather forecasts, recent demand at the same hour, calendar and holidays.
- **Refit:** monthly, on all data public at that month's first forecast.

## How it was tested
1. Trained from March 2024. Features and settings were chosen on July-December 2025.
2. The design was committed (729735c).
3. 2026 was scored: 358 forecasts, 25,776 hours. The first attempt crashed before giving any score,
   because the first month had no past errors to build a range from. That bug was fixed. No feature or
   setting changed.

| 2026 | MAE (MW) | WAPE |
|---|---|---|
| All 72 hours | 1,610 | 2.8% |
| Next day | 1,581 | 2.7% |
| ERCOT's own forecast, next day | 986 | 1.7% |

80% range: 76.6% coverage on 2025 validation, 81.1% on the 2026 test.

## Where it is weak
- **It loses to ERCOT** by about 600 MW on an average day.
- **January 2026 was the worst month** (2,512 MW). Cold snaps are rare in the training data.
- **It ran low on the highest-demand day** (July 22, 2026): 2,595 MW average miss, ERCOT 839 MW.
- **Large customers switching off** are invisible to it: no price or data-centre information.
- Limits of the data are in the [data card](data_card.md).

## Unusual-hour detector
Flags hours at least 5 typical errors from the forecast: 25 hours from mid-July 2025 to December 2026.
Planted demand errors caught: 99% at 30%, 76% at 20%, 16% at 10%. Small errors are missed.
There are no labelled incidents, so flags are prompts to look, not confirmed events.
