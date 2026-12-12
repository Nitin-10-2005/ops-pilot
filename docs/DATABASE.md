# PostgreSQL schema and transactions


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

The database is the serving authority. Alembic migrates before the API reports readiness. Forecast publication uses a run-scoped advisory transaction lock. Manager decisions lock the recommendation row and commit the audit event together. Read [the approval flow](INVENTORY_ENGINE.md) and [recovery runbook](DEPLOYMENT.md).
