# ADR-0007: One static page and Power BI tables; no Next.js, MLflow or Airflow

- Status: Accepted (replaces ADR-0005 and ADR-0006)
- Date: 2026-12-28

## Decision
The dashboard is one HTML page that reads one JSON file. The dbt marts are also exported as CSV for
Power BI. Results are tracked in `reports/metrics.json` under git.

## Why
One region, one forecast a day and two models. A web framework, an experiment server and a scheduler
would add parts to run and explain without improving the forecast or the evidence for it.

## Cost
The page is a snapshot until someone runs `energygrid refresh`. Comparing many experiments would need
a tracker.
