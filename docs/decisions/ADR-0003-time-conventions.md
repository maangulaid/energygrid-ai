# ADR-0003: UTC hour-beginning timestamps everywhere; daily 09:00 Central issuance

- Status: Accepted
- Date: 2026-12-02

## Decision
- Store `timestamptz` in UTC marking the **beginning** of the hour. EIA hour-ending labels
  are converted on ingest (`timeutils.parse_eia_period`).
- Local time (America/Chicago for ERCOT) is derived only for features and display.
- One forecast run per day at 09:00 local, covering T+1 … T+72 hours.
- Data cutoff `C(T) = floor(T - reporting_lag) - 1h`, where the lag is measured from data.

## Consequences
DST days have 23 or 25 local hours but a perfect UTC spine. Tested in `tests/unit/test_timeutils.py`.
