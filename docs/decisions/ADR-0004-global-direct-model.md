# ADR-0004: Global direct multi-horizon model instead of recursive forecasting

- Status: Accepted
- Date: 2026-12-02

## Decision
Train one gradient-boosted model on rows of (issue time, horizon) with `horizon_h` as a
feature and lags anchored at the data cutoff, rather than 72 separate models or a recursive
one-step model.

## Rationale
Avoids recursive error compounding, keeps a single artefact to register and serve, and makes
leakage rules uniform. Per-horizon error is still reported.
