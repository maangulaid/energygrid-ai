# ADR-0001: Identify ERCOT by EIA respondent `ERCO`

- Status: Proposed (verify in M1)
- Date: 2026-12-02

## Context
The project spec refers to ERCOT as EIA region `TEX`. EIA-930 publishes data both per
balancing authority (respondent) and per region. Demand, the day-ahead demand forecast,
net generation and interchange are keyed by respondent.

## Decision
Use respondent `ERCO` as the primary key for ERCOT series and store the region `TEX`
alongside it in `dim_region`.

## Verification (M1)
- [ ] Confirm facet values on `electricity/rto/region-data` via the API facet endpoint.
- [ ] Confirm `TEX` region totals equal `ERCO` totals for a sample month.

## Consequences
Adding regions later is a row in `dim_region` plus a respondent code; no schema change.
