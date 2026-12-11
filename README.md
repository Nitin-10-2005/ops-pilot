# OpsPilot 2.2

OpsPilot is an AI-powered demand forecasting and inventory decision intelligence platform. The backend is a FastAPI modular monolith and the frontend uses React, TypeScript, and Vite. Offline ML training and batch forecasting run separately from the API.

## Start with the independent demo

Use the [synthetic demo quick start](deploy/README.md#standalone-synthetic-demo).
It generates its own sales history, builds a forecast, and supports scenarios,
recommendations and approvals through a separate local stack. Public
deployment remains blocked while the release scan is open.

- [Architecture and PostgreSQL schema](docs/ARCHITECTURE.md)
- [API contracts](docs/API.md)
- [Experiment methodology and evidence locations](docs/EXPERIMENTS.md)
- [Release verification and open findings](RELEASE_AUDIT.md)
- [Post-release learning guide](LEARNING_GUIDE.md)

![Command Center with independently generated synthetic demo data](docs/screenshots/synthetic-command-center.png)

See the [synthetic Forecast Intelligence screenshot](docs/screenshots/synthetic-forecast.png)
and the [release verification record](RELEASE_AUDIT.md) for the security gate
and the checks required before deployment.

## Local setup

Use Python 3.12 and Node.js 20.19+ on the 20.x line or 22.12+.

```sh
python3.12 --version
node --version
npm --version
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
npm ci --prefix frontend
```

The development requirements include offline jobs and pytest. An API-only
environment can install `backend/requirements.txt` instead. On Linux, install
PyTorch with `pip install --no-deps --index-url https://download.pytorch.org/whl/cpu torch==2.15.0`
before the development requirements. `constraints.txt` pins the resolved Python
packages. The Apple Silicon LightGBM wheel needs an
available OpenMP runtime. PyTorch runs in a separate
CPU worker to keep the two wheels' OpenMP runtimes out of the same process.

## Start development

From the repository root, run the API and frontend in separate terminals.

```sh
.venv/bin/python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

```sh
npm run dev --prefix frontend
```

Open [OpsPilot](http://127.0.0.1:5173). The sign-in page checks
`GET /api/v1/health` through Vite. Set up PostgreSQL, publish an M5 run,
and provision the two roles to use the workspace.

## Verify

```sh
.venv/bin/python -m pytest
npm run build --prefix frontend
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:5173/api/v1/health
```

Both HTTP checks should return `{"status":"ok"}` while the development servers are running. If serving the production build, route same-origin `/api` requests to FastAPI.

## PostgreSQL and the M5 pipeline

Set `DATABASE_URL` to your PostgreSQL connection using the `postgresql+psycopg`
scheme. See `.env.example` for the variable names. Export the values in the
shell that starts the API and jobs. Create an empty OpsPilot database and run
`.venv/bin/alembic upgrade head`. `GET /api/v1/ready` checks database access
and the expected migration revision. API liveness is independent of PostgreSQL.

Download `sales_train_evaluation.csv`, `calendar.csv`, and `sell_prices.csv`
from the [University of Nicosia M5 publication](https://doi.org/10.5281/zenodo.10203108)
into `data/raw/`. The ingest job checks the published file hashes. Keep raw
data, curated Parquet, and model bundles outside Git.

```sh
.venv/bin/python -m jobs.ingest --store CA_1 --items 64
.venv/bin/python -m jobs.train DATASET_ID
.venv/bin/python -m jobs.publish RUN_ID
```

Ingest prints the dataset ID and training prints the run ID. Jobs use
`OPSPILOT_DATA_DIR` (default `data`) for snapshots and artifacts. Back up
that storage alongside PostgreSQL. PostgreSQL holds series metadata,
comparisons, and forecast points. The initial sampling rule uses item IDs
independently of future observed sales. The forecast models use historical
unit sales. Calendar events and prices are retained in Parquet and excluded
from forecasting features until their availability at forecast time can be
established.

All methods forecast 28 days from one origin without seeing actuals within that
horizon. Selection uses mean MAE across four chronological validation windows.
The final 28 observed days are an evaluation holdout. After evaluation, all
methods are refit using all observed dates to forecast the following 28 days.
Metrics describe the selected item-store subset and use MAE, RMSE and WAPE.
WAPE is undefined when the observed total is zero. Observed Walmart sales can
understate unconstrained demand. Inventory inputs are explicitly simulated.
The explorer marks a complete all-zero forecast and reports missing or
unverifiable data as an error. New runs include holdout metrics for each
product and day ahead. The scenario and approval screens show the historical
forecast dates. M5 and its derived artifacts remain private pending documented use and redistribution rights. The independent synthetic release follows a separate security gate.

## Accounts and inventory

Provision separate users with the management command. It prompts for passwords.

```sh
.venv/bin/python -m backend.manage analyst@example.com analyst
.venv/bin/python -m backend.manage manager@example.com manager
```

Both roles can view the dashboard, explore forecasts, and simulate scenarios.
Analysts submit and view their own recommendations. Managers can approve or
reject pending recommendations and review audit history. Submission retries
reuse one request ID. Competing decisions serialize in PostgreSQL, with the
state change and audit entry in one transaction.

The scenario lab compares no new order, a period-end order-up-to target, and a
time-phased order that covers projected deficits between its arrival and the
end of the protection period. All three use the same forecast, pack rules,
and scheduled inbound delivery. Orders arrive at the start of the day after
the specified lead days. Shortages carry forward as backorders. Holding and
backorder costs multiply daily ending units by the corresponding daily cost
in the input currency. Safety stock uses the input forecast error estimate
and assumes independent daily errors. A zero error estimate turns safety stock
off. Saved scenarios preserve their assumptions and results separately from
recommendations submitted for approval.

## Browser and container verification

Use a separate PostgreSQL database named `opspilot_browser` for Playwright.
Export its connection as `TEST_DATABASE_URL` and `DATABASE_URL`, set
`OPSPILOT_DATA_DIR` to a test directory, run the migrations, then run
`.venv/bin/python -m backend.tests.seed_browser`. This seeds explicitly
synthetic QA data. The `--accounts-only` option adds test users to an isolated
copy of a real M5 database without changing its forecasts. Never seed QA
accounts into a deployed database.

```sh
OPSPILOT_BROWSER_CHANNEL=chrome npm run test:e2e --prefix frontend
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:8080/api/v1/ready
```

Playwright expects the development servers to be running. Omit
`OPSPILOT_BROWSER_CHANNEL` to use the Playwright-managed Chromium browser.
See [the deployment runbook](deploy/README.md) for Docker job commands, cloud
configuration, and deployment verification.

## OpsPilot 2.0 experiments

The original `jobs.ingest` and `jobs.train` commands reproduce the existing
64-series baseline. Use the following separate pipeline for advanced profiles.

```sh
.venv/bin/python -m pip install -r jobs/requirements-advanced.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m jobs.ingest --profile expanded
.venv/bin/python -m jobs.advanced train DATASET_ID --profile expanded --trials 3
.venv/bin/python -m jobs.advanced publish RUN_ID
MLFLOW_ENABLE_TELEMETRY=false .venv/bin/python -m jobs.registry register RUN_ID
MLFLOW_ENABLE_TELEMETRY=false .venv/bin/python -m jobs.registry promote RUN_ID
```

Use `smoke` first on a new host. Promotion operates on validation windows.
`jobs.registry rollback RUN_ID` accepts a previously activated run in the
same dataset. All registry files, model artifacts, and screenshots of M5
experiments belong in ignored private storage. The nominal interval and
historical evaluation scores describe an experiment, with no live service
claim.

The Scenario Laboratory supports repeated orders and disruption settings.
Inventory Intelligence compares policy combinations under a purchasing cap.
Forecast Intelligence provides interactive intervals and CSV export from the
authorized forecast view. The Model Observatory and Data Quality Center
display saved run diagnostics. System Administration is manager-only.

See [the learning guide](LEARNING_GUIDE.md) for the full pipeline and
[the deployment runbook](deploy/README.md) for optional profiles and the
external-release gate.
