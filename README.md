# OpsPilot

<img src="docs/assets/wordmark.svg" alt="OpsPilot wordmark" width="230">

**Demand forecasting that leads to reviewable replenishment decisions.**

[![Hosted CI](https://github.com/Nitin-10-2005/opspilot/actions/workflows/ci.yml/badge.svg?branch=v2.2.0-rc.1)](https://github.com/Nitin-10-2005/opspilot/actions/runs/48783778369)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB)
![React and TypeScript](https://img.shields.io/badge/React-TypeScript-3178C6)

[Local demo](#quick-start) · [Screenshot gallery](docs/SHOWCASE.md) · [Engineering docs](docs/INDEX.md) · [Release evidence](RELEASE_AUDIT.md)

> **Private release candidate · `v2.2.0-rc.1`.** Functional checks passed. The strict container scan failed, so public deployment remains blocked.

## From forecast to approved decision

A demand estimate alone leaves a planner to answer what to order, when it arrives, and how much the decision costs if the forecast is wrong. OpsPilot brings those steps into one workspace. It connects origin-dated forecasts to comparable replenishment policies and stores the evidence a manager used to approve or reject an order recommendation.

1. **Inspect demand.** Compare observed sales, 28-day forecasts, historical errors and uncertainty where calibrated bounds exist.
2. **Evaluate replenishment.** Compare timed orders and alternatives using the same lead times, stock, service assumptions and daily holding and backorder costs. Inventory Intelligence compares policy combinations under a purchasing cap.
3. **Submit and review.** The analyst saves a scenario and submits a recommendation. A manager reviews its original forecast, assumptions and costs. PostgreSQL records the decision and its audit event together.

![Operations Command Center with a pending synthetic recommendation and historical model comparison](docs/assets/screenshots/command-center.jpg)

| Forecast and uncertainty | Scenario and cost comparison |
| --- | --- |
| ![Observed sales, 28-day forecast and nominal prediction interval](docs/assets/screenshots/forecast-intelligence.jpg) | ![Scenario form and policy cost comparison](docs/assets/screenshots/scenario-laboratory.jpg) |
| **Approval evidence** | **Model diagnostics** |
| ![Manager review with saved inventory assumptions](docs/assets/screenshots/approval-center.jpg) | ![Model Observatory with rolling validation and historical metrics](docs/assets/screenshots/model-observatory.jpg) |

[All eight views, dark mode, Grafana and MLflow](docs/SHOWCASE.md)

## Architecture

```mermaid
flowchart LR
  Browser["React workspace"] --> Web["Nginx or local Vite /api proxy"]
  Web --> API["FastAPI modular monolith"]
  API --> PG[("PostgreSQL serving state")]
  API --> PQ[("Verified Parquet observations")]
  Data["Local M5 or independent demo data"] --> Jobs["Offline ingest, train and publish"]
  Jobs --> PQ
  Jobs --> PG
  Jobs --> MLflow["Local MLflow tracking and registry"]
  API --> Prom["Prometheus"]
  Prom --> Graf["Grafana"]
```

The API serves published forecasts and handles transactional decisions. CPU-bound fitting, backtests and forecast publication run separately. The offline pipeline verifies inputs, builds a dated Parquet snapshot and scores origin-limited forecasts on chronological windows. It then refits on available observations and publishes a checksum-verified batch. MLflow records experiment evidence. PostgreSQL records activation and rollback decisions. Prometheus and Grafana observe the local application and pipeline. [System and database design](docs/ARCHITECTURE.md) · [ML pipeline](docs/ML_PIPELINE.md) · [MLOps](docs/MLOPS.md)

### Measured model comparison

The table uses an independent advanced showcase run on **16 generated item–store series, 6,720 observations and a 28-day horizon**. All methods scored the same 448 historical reporting targets. Selection used mean MAE from three earlier windows. Coverage reports the observed hit rate of a nominal 80% interval.

| Model | Selection MAE | Historical MAE | Historical WAPE | Interval coverage |
| --- | ---: | ---: | ---: | ---: |
| Seasonal naive | 1.818 | 1.801 | 57.68% | 87.50% |
| TSB | **1.460** | **1.448** | **46.38%** | 83.26% |
| LightGBM Poisson | 1.476 | 1.472 | 47.13% | 83.93% |
| XGBoost Poisson | 1.480 | 1.466 | 46.95% | 84.82% |
| PyTorch GRU | 3.113 | 3.062 | 98.05% | 83.71% |

This small synthetic comparison supports inspecting the workflow. The GRU struggled at the smoke budget. Sparse sales and reused historical windows limit interpretation. The default demo uses the three baseline models and publishes 1,344 forecasts. The gallery adds the one-off advanced run to show intervals and MLflow. [Benchmark dates, baseline, metrics and limitations](docs/EXPERIMENTS.md)

### Engineering stack

| Domain | Tools |
| --- | --- |
| UI and API | React, TypeScript, Vite, ECharts, FastAPI and Pydantic |
| Storage and processing | PostgreSQL, SQLAlchemy, Alembic, Pandas, DuckDB and Parquet |
| Forecasting and tracking | Seasonal naive, TSB, LightGBM, XGBoost, PyTorch, Optuna and MLflow |
| Testing and operations | pytest, Playwright, Docker Compose, GitHub Actions, Trivy, Prometheus and Grafana |

## Quick start

Use Docker Compose and OpenSSL from the repository root. The demo creates its own data and uses loopback. Choose the analyst and manager passwords when prompted.

```sh
umask 077
config="$HOME/.opspilot-demo.env"
if [ ! -e "$config" ]; then
  for role in POSTGRES MIGRATE API WORKER; do
    printf 'DEMO_%s_PASSWORD=%s\n' "$role" "$(openssl rand -hex 24)"
  done > "$config"
fi
docker compose --env-file "$config" -f compose.demo.yaml up -d --build --wait
docker compose --env-file "$config" -f compose.demo.yaml run --rm --no-deps migrate python -m backend.manage analyst@example.invalid analyst
docker compose --env-file "$config" -f compose.demo.yaml run --rm --no-deps migrate python -m backend.manage manager@example.invalid manager
curl -fsS http://127.0.0.1:8182/api/v1/ready
```

Open [OpsPilot locally](http://127.0.0.1:8182) and sign in. Start in Forecast Intelligence, simulate a recommendation as analyst, then review it as manager. The [runbook](docs/DEPLOYMENT.md) covers seed replay, custom ports, monitoring and recovery.

## Verification and boundaries

- **Release functional checks passed.** Local coverage was 27 PostgreSQL-backed pytest tests and 12 Playwright tests. Hosted coverage was 27 pytest tests and eight Playwright tests, plus frontend and Docker builds. The private M5 browser cases run locally.
- **Hosted CI remains red at the security gate.** Trivy found 47 high findings each in the API and synthetic seed images, and one in the HTTPS edge. No critical findings were reported in the scanned release images. Public production and capacity remain unverified. [Hosted release check](https://github.com/Nitin-10-2005/opspilot/actions/runs/48783778369)
- **Data and results are bounded.** OpsPilot’s original historical runs use Walmart M5 sales. Sales can understate unconstrained demand, forecasting diagnostics are historical, and inventory outcomes are simulations. No actual operational savings or live forecast performance is claimed.

The original M5 dataset is credited to the M5 Forecasting Competition and the University of Nicosia publication. Its redistribution rights for this project remain unverified. M5 files and derived artifacts stay in permitted local storage. No source-code license has been added to the repository. [Dataset publication](https://doi.org/10.5281/zenodo.10203108) · [Security policy](SECURITY.md)

## Repository map

```text
backend/     FastAPI application, domain logic, Alembic and pytest
frontend/    React workspace, Vite and Playwright
jobs/        Ingestion, forecasting, evaluation and registry
deploy/      Proxy, database grants, monitoring and image scan config
docs/        Engineering guides, screenshots and demo
.github/     Hosted CI workflow
```

[Documentation index](docs/INDEX.md) · [API](docs/API.md) · [Database](docs/DATABASE.md) · [Inventory engine](docs/INVENTORY_ENGINE.md) · [Learning guide](LEARNING_GUIDE.md) · [Release audit](RELEASE_AUDIT.md)
