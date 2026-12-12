# Architecture and data boundaries

```mermaid
flowchart LR
    Browser["Browser · React / TypeScript"] --> Edge["Optional TLS edge · Caddy"]
    Browser --> Web
    Edge --> Web["Nginx · same-origin /api"]
    Browser -. "local development" .-> Vite["Vite proxy"]
    Web --> API["FastAPI modular monolith"]
    Vite --> API
    API --> PG[("PostgreSQL · serving and audit state")]
    API --> Data[("Read-only curated Parquet")]
    Offline["Offline jobs · Pandas, DuckDB, LightGBM, XGBoost, PyTorch"] --> PG
    Offline --> Data
    Offline --> Store[("Private model bundles and MLflow")]
    Prometheus --> API
    Prometheus --> Node["Node exporter"]
    Grafana --> Prometheus
```

The browser never connects directly to PostgreSQL, MLflow or the metrics
endpoint. Requests stay in one API process. Database access and business
logic live in the corresponding backend modules. Vite is development/build
tooling and Nginx serves its compiled output. The API grants and file mount
are read-only for forecasts. Offline CLI jobs publish forecasts separately.

```mermaid
flowchart TD
    Raw["Permitted local M5 CSVs"] --> Verify["Verify source hashes and schema"]
    Verify --> Profile["Sample item–stores without demand outcomes"]
    Profile --> Snapshot["Curated and hashed Parquet"]
    Snapshot --> Split["Chronological tuning, selection, calibration and reporting"]
    Split --> Fit["Refit through final observed date"]
    Fit --> Bundle["Manifest, model artifacts and 28-day forecast batch"]
    Bundle --> Integrity["Verify source, artifacts, keys, bounds and replay"]
    Integrity --> Rows["Immutable forecast points"]
    Bundle --> MLflow["Private tracking and registered versions"]
    MLflow --> Gate["Validation-only promotion or historical rollback"]
    Gate --> Ledger["Append-only PostgreSQL activation"]
    Rows --> Inventory["Simulation, saved assumptions and recommendation"]
    Inventory --> Audit["Manager decision and audit event in one transaction"]
```

The standalone demo Compose file creates PostgreSQL, dataset storage and
accounts separately. `jobs/synthetic.py` generates its own observations
and `jobs/demo.py` trains and publishes them. The demo database constrains
dataset identity and startup requires independent provenance, a published
batch and a matching Parquet checksum. The web and API images contain code
and dependencies only. The private stack retains the original M5 files,
versions, and loopback restriction.

The optional HTTPS image uses the upstream Caddy release and an explicit
rebuild for patched Go modules. CI scans the effective release images
separately from the source publication check. See the
[release evidence](../RELEASE_AUDIT.md) for the open deployment gate.

The [database guide](DATABASE.md) shows the ER diagram and durability rules.

## Technology decisions and trade-offs

- React and TypeScript keep the interactive decision workspace modular. Vite handles local development and builds, while Nginx serves compiled files and preserves same-origin sessions.
- FastAPI keeps authenticated reads and decisions in one deployable API. PostgreSQL and SQLAlchemy give decisions transactional persistence. Alembic makes schema changes reviewable. Offline jobs isolate CPU and memory demand, at the cost of batch freshness.
- DuckDB and Parquet suit local columnar scans. Keeping observed files apart from the serving database makes backup and checksum coordination operational requirements.
- MLflow records experiment evidence without becoming the serving control plane. The local SQLite store is simple to reproduce and has single-host limits.
- Prometheus and Grafana show service behavior without exposing the scrape endpoint through Nginx. Published model diagnostics use historical labels.
