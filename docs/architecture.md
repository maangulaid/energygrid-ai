# Architecture

```mermaid
flowchart TB
  subgraph Sources
    EIA[EIA API v2 · EIA-930]
    OMA[Open-Meteo archive · observed]
    OMH[Open-Meteo historical forecast · as issued]
    OMF[Open-Meteo forecast · live]
  end
  subgraph Ingestion
    CLI[energygrid ingest · retries · watermarks]
    RAW[(Raw zone · gzip JSON + manifest)]
    VAL{pandera validation}
    QUA[(ops.quarantine)]
  end
  subgraph Warehouse[PostgreSQL]
    R[raw.*] --> S[staging.* · dbt] --> M[marts.*]
  end
  subgraph ML
    F[As-of feature builder]
    T[Train · rolling-origin backtest]
    REG[(MLflow registry)]
    P[Daily batch inference]
    SC[Scoring · drift · anomalies]
  end
  Sources --> CLI --> RAW --> VAL
  VAL -->|valid| R
  VAL -->|invalid| QUA
  M --> F --> T --> REG --> P --> FC[(ml.forecast)]
  FC --> SC
  M --> API[FastAPI · read-only role]
  FC --> API
  API --> WEB[Next.js dashboard]
```

## Boundaries
- **Raw zone** is append-only. Revisions arrive as new files; the warehouse keeps the latest
  value and a revision count.
- **Training** is a batch job; the API never trains or writes.
- **Feature builder** is the only path from warehouse to model and enforces the issue-time cutoff.

See [MASTER_PLAN.md](MASTER_PLAN.md) §3 for the component table and non-functional rules.
