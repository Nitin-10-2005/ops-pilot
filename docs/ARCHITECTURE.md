# Architecture and data boundaries

```mermaid
flowchart LR
    Browser["Browser · React / TypeScript"] --> Edge["Optional TLS edge · Caddy"]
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

## Database schema

```mermaid
erDiagram
    DATASETS ||--o{ SERIES : contains
    DATASETS ||--o{ MODEL_RUNS : evaluates
    MODEL_RUNS ||--o{ FORECAST_POINTS : publishes
    SERIES ||--o{ FORECAST_POINTS : identifies
    MODEL_RUNS ||--o{ MODEL_ACTIVATIONS : activates
    ACCOUNTS ||--o{ LOGIN_SESSIONS : owns
    ACCOUNTS ||--o| LOGIN_LIMITS : throttles
    ACCOUNTS ||--o{ SAVED_SCENARIOS : saves
    ACCOUNTS ||--o{ RECOMMENDATIONS : submits
    MODEL_RUNS ||--o{ SAVED_SCENARIOS : anchors
    MODEL_RUNS ||--o{ RECOMMENDATIONS : anchors
    SERIES ||--o{ SAVED_SCENARIOS : references
    SERIES ||--o{ RECOMMENDATIONS : references
    RECOMMENDATIONS ||--o{ AUDIT_EVENTS : has
    ACCOUNTS ||--o{ AUDIT_EVENTS : acts
```

| Table | Keys and invariants |
| --- | --- |
| `datasets`, `series` | Dataset fingerprint and JSONB provenance, with composite series key `(dataset_id, id)`. The Parquet holds the observations. |
| `model_runs`, `forecast_points` | Run UUID and immutable manifest. Point key `(run_id, model, series_id, target_date)`. Composite foreign keys prevent cross-dataset pairing. Unit values are finite and nonnegative. Interval bounds are both absent or ordered around the point. |
| `model_activations` | Model-run/dataset foreign key, action and MLflow version. Latest activation is the serving preference for a dataset. |
| `accounts`, `login_sessions`, `login_limits` | Unique email, role and salted hash. Sessions store token digests and expiry. Login attempts have a per-account database window. |
| `saved_scenarios`, `recommendations` | Client UUID provides idempotency. Author, original run, series and model link the JSONB assumptions and results to the historical decision context. |
| `audit_events` | Actor, decision, timestamp and reason. A partial unique index allows only one terminal decision per recommendation. The API can insert audit rows but cannot change or delete them. |

See [SQLAlchemy models](../backend/models.py) and [Alembic revisions](../backend/migrations/versions/).
Database roles are provisioned by [db_roles.py](../deploy/db_roles.py).
