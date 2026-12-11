# Accelerated release backlog

Target two to three intensive development days. A batch is complete when its core behavior is verified through its normal entry points and unresolved items are recorded in `PROGRESS.md`.

| Batch | Deliverables | Evidence required |
| --- | --- | --- |
| 1. Data and forecasting | Preserve API/UI health flow, fix known browser compatibility issue, add PostgreSQL/SQLAlchemy/Alembic, ingest a real M5 subset with Pandas and DuckDB to Parquet, run seasonal naive, LightGBM, and PyTorch on fixed 28-day horizons, persist versioned artifacts, model comparisons, and batch forecasts. | Real M5 provenance and row counts, migration, chronological tests, three-model evaluation, replayable artifacts, and verified PostgreSQL forecast rows. |
| 2. Inventory and access | Implement replenishment and scenario services with simulated inventory assumptions, secure analyst and manager accounts, persist recommendations, enforce approval transitions, and record audit history. Expose forecast and inventory APIs. | Database round trips, role and object authorization tests, approval race and audit invariants, and inventory edge cases. |
| 3. Operations UI and release | Deliver dashboard, forecast explorer, and inventory scenario lab in React. Integrate approval workflows. Add Playwright coverage, Docker images/Compose, GitHub Actions, and cloud runbook. | Browser tests through the real app, clean build and startup, CI configuration and actual run status, and release smoke checks. External deployment requires authorization. |

Observed M5 sales and prices are historical records. Inventory starting balances, lead times, service targets, and scenario settings must be explicitly labeled as simulated assumptions. M5 sales can understate unconstrained demand. The release needs a clean authorization boundary, repeatable migrations/jobs, and uncertainty about data/model coverage documented.

## Handoff

Batches 1–3 are implemented and verified locally. The CPU jobs and browser
workflow passed in the local Compose stack. GitHub Actions has a workflow
file and awaits an authorized push and hosted run. Cloud rollout awaits a
target, external authorization, and the environment checks in `deploy/README.md`.

## Stabilization sprint

- Restore integrity for forecast replay and observed sales and validate runtime database roles.
- Compare inventory policies and daily costs, save scenario snapshots, and show the saved forecast and assumptions before decisions.
- Separate zero forecasts from unavailable data and add rolling-origin and holdout diagnostics.
- Pin build inputs and exercise the release locally. External redistribution and public deployment require verified M5 rights or a suitably licensed replacement.

## OpsPilot 2.0

| Priority | Batch | Acceptance evidence |
| --- | --- | --- |
| 1 | A. Data and forecasting | Rerun the stabilized regression baseline. Preserve its 64-series snapshot and training entry points. Measure balanced M5 profiles, bounded rolling experiments, calibrated intervals, diagnostics, and replay. Label reused historical evaluation windows. |
| 2 | B. MLOps and inventory | Track restricted experiments locally in MLflow. Check promotion and rollback. Evaluate repeated replenishment policies on identical demand and disruption paths, with costs, service, sensitivity, and purchasing limits. |
| 3 | C. Product experience | Integrate operational and administrative views with authenticated data. Verify keyboard navigation, readable charts, realistic empty states, mobile layout, and saved decisions with browser checks. |
| 4 | D. Operational readiness | Verify container profiles, migrations, metrics, scanning, and backup procedures. Audit every release requirement and update the deferred learning guide. Public M5 remains blocked. |
