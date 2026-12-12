# Model tracking, publication and promotion

```mermaid
flowchart TD
  Job["Offline advanced experiment"] --> Bundle["Manifest, checksums, models and forecasts"]
  Bundle --> Verify["Validate observed data, artifact hashes and batch keys"]
  Verify --> Points["Publish immutable points to PostgreSQL"]
  Bundle --> MLflow["Record parameters, scores and artifacts in local MLflow"]
  MLflow --> Check["Verify registered bundle"]
  Points --> Gate["Compare validation windows and MAE"]
  Check --> Gate
  Gate --> Ledger["Append promotion or historical rollback"]
  Ledger --> API["Serving preference in Forecast Intelligence"]
```

MLflow uses SQLite and local artifact storage. PostgreSQL owns operational activation. Registration publishes first and checks the saved MLflow artifact mirror. Promotion requires more than 2% selection MAE improvement over seasonal naive. With an incumbent, it also requires identical selection windows and a lower score. Rollback accepts only previously activated runs and appends to the ledger. The default synthetic seed runs the baseline without MLflow. External artifact stores and live training orchestration are outside this release.

```sh
MLFLOW_ENABLE_TELEMETRY=false .venv/bin/python -m jobs.registry register RUN_ID
MLFLOW_ENABLE_TELEMETRY=false .venv/bin/python -m jobs.registry promote RUN_ID
MLFLOW_ENABLE_TELEMETRY=false .venv/bin/python -m jobs.registry rollback PREVIOUS_RUN_ID
```

[Registry code](../jobs/registry.py) · [Forecast publisher](../jobs/publish.py) · [Historical and operational monitoring](DEVOPS.md)
