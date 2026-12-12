# OpsPilot engineering progress

The detailed local development history through 2.1 is archived in ignored
`data/v2.2-qa/private/progress-through-2.1.md`. It contains private M5 run
details and measurements. This file is suitable for the code repository.

## Through 2.1

- Established the FastAPI modular monolith, React workspace, PostgreSQL
  persistence, Alembic and isolated offline training.
- Added deterministic ingestion, chronological evaluation, calibrated
  intervals, and model registration and activation. Preserved the original
  compact baseline and historical artifacts.
- Implemented inventory simulation, saved scenarios, recommendations,
  analyst/manager approval, database least privilege, and audit history.
- Redesigned and visually checked all eight views at desktop, tablet and
  mobile sizes in light and dark. The private before/after gallery remains
  under ignored local data.

## 2.2 final stabilization

- Moved the run selector into the page heading where it is the only filter
  and added a historical error comparison to the Command Center.
- Added registry artifact re-verification, safe registration concurrency,
  release-safe Docker contexts, an independent synthetic stack and a TLS
  overlay. The synthetic database rejects all other dataset keys and the
  API starts only with the verified independent dataset and its forecasts.
- Added PostgreSQL and pipeline Prometheus measurements and expanded Grafana
  to 12 panels. Rehearsed migration, database outage, HTTPS and recovery.
- Preserved the unchanged high/critical release gate. Actual checks and
  remaining security and external authorization blockers are recorded in
  [release evidence](RELEASE_AUDIT.md).

## v2.2.0-rc.1 checkpoint

- Fixed the Scenario Laboratory form resetting when products finished
  loading. The new Playwright regression holds back the series response.
- Rebuilt Caddy 2.11.9 with fixed x/net and compress versions. Trivy still
  reports 47 highs each for the API and seed worker and one for the edge.
  The web and synthetic database images have zero high or critical findings.
- Verified 27 PostgreSQL-backed tests, 12 Playwright tests, the Vite build
  and an independent synthetic replay from an isolated source export.
  Keep further work limited to release blockers and hosted CI verification.

## Portfolio and learning handoff

- Reorganized the README and engineering guides. Kept application source,
  release gates, and the tagged checkpoint intact.
- Captured the independent demo and a one-off advanced synthetic run with
  Playwright. Published its measured results, all eight views, operational
  tooling, dark mode, and an animated forecast-to-approval walkthrough.
- Verified fresh Compose readiness and database grants, the standalone
  Playwright workflow, the Vite build, and 27 PostgreSQL-backed tests.
