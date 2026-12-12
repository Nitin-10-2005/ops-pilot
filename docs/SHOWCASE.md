# OpsPilot screenshot gallery

Playwright captured these screens from the running tagged application using a
1440 × 900 desktop viewport. Longer pages extend below the fold. The only
input data is the independently generated synthetic panel and disposable demo
accounts. The advanced showcase run includes nominal intervals and its bundle
registered in the isolated local MLflow instance. The standard quick start
loads the baseline run. [Measured showcase results](EXPERIMENTS.md) · [Local setup](DEPLOYMENT.md)

## Forecast-to-approval walkthrough

The 13-second animation follows four actual application states. It moves
from an interval forecast to a simulated inventory comparison, manager
review and the persisted approval audit. [Open the animated WebP](assets/demo/forecast-to-approval.webp)

## Planning

### Operations Command Center

Pending recommendation, selected model and historical comparison.

![Operations Command Center](assets/screenshots/command-center.jpg)

### Forecast Intelligence

Observed synthetic sales, 28-day forecasts, forecast origin and LightGBM’s nominal 80% interval.

![Forecast Intelligence](assets/screenshots/forecast-intelligence.jpg)

### Inventory Intelligence

Purchasing budget, selected policies and simulated remaining stockout risk.

![Inventory Intelligence](assets/screenshots/inventory-intelligence.jpg)

### Scenario Laboratory

Matched replenishment assumptions, daily holding and backorder costs, and policy comparison.

![Scenario Laboratory](assets/screenshots/scenario-laboratory.jpg)

## Review and diagnostics

### Approval Center

The manager sees the original forecast context and saved assumptions. The
follow-up capture shows the decision and existing submission event.

![Recommendation review](assets/screenshots/approval-center.jpg)

[Open the persisted approval and audit history capture](assets/screenshots/approval-audit.jpg)

### ML Model Observatory

Historical model scores, rolling validation windows, diagnostics and feature gain.

![ML Model Observatory](assets/screenshots/model-observatory.jpg)

### Data Quality Center

Dataset provenance and historical drift indicators for consecutive observed windows.

![Data Quality Center](assets/screenshots/data-quality.jpg)

### Administration

Manager-only access to account counts, data restrictions and readiness.

![System Administration](assets/screenshots/administration.jpg)

### Dark mode

The same advanced forecast rendered with the dark palette.

![Forecast Intelligence in dark mode](assets/screenshots/dark-forecast.jpg)

## Operational tooling

### Grafana monitoring

The capture shows service and VM telemetry. The dashboard also includes PostgreSQL panels.
Sparse requests reflect a local demo. These charts do not show live demand accuracy.

![Grafana OpsPilot operations dashboard](assets/screenshots/grafana.jpg)

### MLflow tracking

The isolated local MLflow UI shows the synthetic experiment and its
logged parameters and metrics.

![MLflow experiment run](assets/screenshots/mlflow-tracking.jpg)

### MLflow model registry

Version 1 of the independent experiment bundle. Registration alone does
not activate the run for serving.

![MLflow registered model version](assets/screenshots/mlflow-registry.jpg)
