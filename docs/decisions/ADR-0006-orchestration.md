# ADR-0006: CLI jobs first, Airflow later

- Status: Superseded by ADR-0007
- Date: 2026-12-02

## Decision
M2–M5 run pipeline steps as `energygrid` CLI commands on a simple schedule. Airflow DAGs are
added in M6 behind a docker-compose profile once task dependencies are stable. Spark is out of
scope unless a documented scale need appears (a single region at hourly grain is ~50k rows/year).
