# OpsPilot reverse-engineering guide

This reference follows the implemented system from dataset to decision. The repository progress log records measured results and release gates.

## 1. Run the system and map its boundaries

- Start with `README.md`, `compose.yaml`, and `docs/DEPLOYMENT.md`. The web proxy serves the React app and same-origin API. PostgreSQL stores serving state. The offline jobs own ingestion, training, tracking, and batch publication.
- Read `backend/main.py`, `backend/db.py`, and `deploy/db_roles.py`. Bootstrap, migration, API, and worker identities have different privileges. Follow `backend/security.py` for session cookies, exact origin validation, login limits, and role dependencies.
- Follow `frontend/src/features/operations/Workspace.tsx` from hash navigation to the shared run, store, category, product, and model filters. `frontend/src/api.ts` controls errors, deadlines, and session expiration.

## 2. Reproduce the datasets

- `jobs/ingest.py` checks the upstream CSV checksums, projects and unpivots daily sales, verifies calendar and price joins, and publishes Parquet before PostgreSQL registration. The old 64-series `CA_1` path keeps its original fingerprint.
- `jobs/profiles.py` defines 30, 240, 1,200, and 3,000 series per experiment profile. Sampling ranks immutable series IDs within each store and category. It uses no sales outcomes. Profiles cap history, training origins, tree rounds, and GRU epochs.
- `jobs/synthetic.py` independently generates a separate demo from seeded Poisson samples. It requires an isolated database and data root. M5 and its derivatives remain restricted.
- `backend/data_integrity.py` verifies Parquet hashes. Inspect `backend/api/v1/forecasts.py` for date coverage, null intervals on legacy records, and chart data provenance.

## 3. Trace forecasting and evaluation

- `jobs/forecasting.py`, `jobs/estimators.py`, and `jobs/train.py` preserve the stabilized seasonal-naive, LightGBM, and feed-forward baseline. `jobs/advanced_features.py` constructs lag, rolling, sparse-demand, historical price/event, hierarchy, and date-derived calendar features. Price and event inputs are restricted to historical observations at each origin.
- `jobs/advanced_models.py` compares seasonal naive, TSB, LightGBM Poisson, XGBoost Poisson, and a direct sequence-to-vector GRU. TSB updates demand-occurrence probability each period and demand size only on positive demand. `jobs/gru.py` isolates PyTorch's OpenMP runtime and standardizes only the training features. Tree gain is model-specific explanation and is not a causal estimate.
- `jobs/advanced.py` reserves two origins for tuning, three for selection, two for interval calibration, and the final historical window for reporting. The final window was previously examined, so it is a reused benchmark. Refitting on all observed sales happens after evaluation.
- `jobs/advanced_metrics.py` computes MAE, RMSE, bias (forecast minus actual), WAPE, RMSSE, subset bottom-level revenue-weighted RMSSE, quantile pinball losses, coverage, and interval width. RMSSE uses first differences after the first sale. Zero scale is excluded and weightless cases remain undefined. The weighted score does not reproduce the full M5 hierarchy. The 80% interval uses the finite-sample empirical absolute-residual order statistic by horizon, clipped at zero on the lower side. Dependencies across days and series limit calibration guarantees.
- The expanded and smoke benchmarks selected different model families. Their measured scores and resource use remain in the private experiment report and original manifests. See [methodology](docs/EXPERIMENTS.md).

## 4. Follow a model into the application

- `jobs/advanced.py publish` validates the manifest, artifacts, observed data checksum and exact key coverage before handing rows to `jobs/publish.py`. The publisher serializes competing writes for each run and rejects drift in existing keys, forecasts, or intervals.
- `jobs/registry.py` records model metrics and artifacts to a local MLflow SQLite store. PostgreSQL is the serving authority. Promotion requires greater than 2% validation-MAE improvement over seasonal naive and a better comparable score than the active run. Rollback restores an earlier activated immutable version. An unactivated run can still be inspected in Forecast Intelligence.
- `backend/api/v1/operations.py` exposes authenticated quality, model, and historical drift summaries. Administration is manager-only. Historical drift compares observed consecutive windows. There are no live sales outcomes in this workspace.

## 5. Follow inventory and approvals

- `backend/inventory.py` preserves single-order no-order, period-end and time-phased comparisons. `backend/multi_period.py` also runs repeated ordering and reorder-point policies over the same scenario path. Receipts arrive before the day's demand. Newly unmet demand becomes backlog. Negative balances within 1e-9 units are treated as zero.
- Holding cost and shortage cost charge daily ending on-hand and backlog. Fixed order cost charges each placed order. Immediate fill rate divides immediately served new demand by new demand. Cycle service is the share of completed review windows with no end-of-day backlog. Deterministic ±20% demand sensitivity is not a real-world stockout probability. Error-derived safety stock converts pooled historical interval widths into an approximate daily standard deviation, with an independent-day protection-period assumption.
- Budget planning enumerates feasible combinations of four precomputed policies for up to seven distinct series. Its objective minimizes simulated operating cost within exact decimal purchasing spend. It is neither a continuous optimization over arbitrary order quantities nor a supplier-capacity solver.
- `backend/recommendations.py` persists snapshots and audit events, locks recommendations during decisions, and supports idempotent saves and submissions. `backend/models.py` and `backend/migrations/versions/` define durability and constraints.

## 6. Verify and debug

- Run `pytest` against a migrated disposable PostgreSQL database. Run frontend lint, TypeScript, and Playwright. The ordinary browser tests expect synthetic fixtures. Expanded browser tests explicitly use a private M5 preview and write screenshots only to the configured private artifact path.
- Add `compose.training.yaml` for optional training libraries or `compose.monitoring.yaml` for the optional Prometheus, infrastructure, and Grafana stack. Metrics use bounded route labels. The supplied Grafana dashboard has request, latency, and resource panels. Docker's infrastructure metrics describe the Linux VM on Apple Silicon.
- Read `.github/workflows/ci.yml` for pinned checks and Trivy policy. Debug a migration, checksum, model, or readiness failure at the first failing boundary. Keep database and artifact backups coordinated. Hosted CI and external deployment require authorization.

## 7. Read the formulas before changing a model

### Demand models

- In `jobs/forecasting.py` and `jobs/estimators.py`, a supervised row
  uses the previous 28 days and summary features. Each label is a future
  offset from the same origin. Seasonal naive repeats the last seven
  observations over the next 28 days. The LightGBM baseline minimizes
  L1 regression error with direct offset features. The baseline neural
  network in `jobs/torch_model.py` applies a 64-unit ReLU layer and emits
  a 28-value vector. It fits Smooth L1 on `log(1 + y)` with Adam and
  converts back with `expm1` before clipping.
- In `jobs/advanced_models.py`, TSB updates occurrence probability
  `p_t = p_(t-1) + beta * (1[y_t > 0] - p_(t-1))`. Positive sales
  update size `s_t = s_(t-1) + alpha * (y_t - s_(t-1))` after the
  first observed sale. Zero days do not change size. Its forecast is
  `p_t * s_t` for every day. This handles intermittent demand while
  assuming the resulting daily rate stays constant.
- The advanced trees model counts with a log-link Poisson objective.
  Their direct features use a single historical window plus deterministic
  calendar features for each future day. A tree sequence can model
  nonlinear effects, but gain importance depends on split choices,
  related features, and the training distribution. It is useful for
  debugging, without causal or per-item interpretation.
- In `jobs/gru.py`, the GRU update and reset gates control how the
  hidden state carries older demand forward. The final 24-dimensional
  state is concatenated with fold-standardized tabular features before a
  two-layer head. The loss trains on log-transformed targets with Smooth
  L1. The process loads array files with pickle disabled. A separate
  process prevents OpenMP conflicts with LightGBM on Apple Silicon.
- `jobs/advanced_features.py` has the origin-indexed feature contract.
  The lookback is 56 days. For a training origin (t), inputs use
  dates before the target starts and the entire 28-day target must end
  by the fold cutoff. Missing historical weekly price uses a sentinel.
  Cyclical input `sin(2*pi*d/period)` plus cosine preserves wraparound.
  Store, category, department and state are historical dimensions.
  The IDs are ranked by hash within store/category before outcomes
  are observed.

### Evaluation and calibration

Measure different properties on the same actuals and forecast origins.
For point error `e = prediction - actual`, MAE is `mean(abs(e))`,
RMSE is `sqrt(mean(e^2))`, and signed bias is `mean(e)`. WAPE is
`sum(abs(e)) / sum(actual)` and is missing for zero denominators.
The RMSSE implemented for each series divides future MSE by the mean
squared one-day training differences after the first sale, then takes
the square root. The subset weight is the last 28 observed days'
revenue. Aggregate RMSSE excludes zero scales and the weighted form
is restricted to valid bottom-level series.

For coverage (c=0.8), pool absolute residuals separately by horizon
and pick order statistic `min(n, ceil((n + 1) * c))` (one-based).
The bounds are `max(0, forecast - width)` and `forecast + width`.
Coverage counts inclusive hits and interval width averages the bound
differences. For residual `u = actual - bound`, pinball loss at quantile
`q` is `max(q*u, (q-1)*u)`. Report historical performance with the
original ignored artifact manifests. Distribution shifts, panel
dependence and two calibration folds limit coverage claims.

## 8. Follow each business transaction

- Login derives a salted scrypt password key and compares it in constant
  time. The cookie stores a random token and PostgreSQL stores only its
  SHA-256 digest. The API checks expiry, account status and role. Exact
  same-origin checks protect writes. Cookies become Secure on HTTPS.
  PostgreSQL login limits survive API restarts.
- The forecast view reads versioned batch outputs plus a checksum-verified
  observed file. `backend/forecast_data.py` requires all 28 target dates.
  CSV exports precisely the already-authorized response. An unavailable
  value stays unavailable. True zero values remain visible.
- With signed inventory (B), receipts (R), and demand (D), ending
  balance follows `B_t = B_(t-1) + R_t - D_t`. Negative balances are
  backorders. The single-order quantity compares the largest deficit
  after order arrival with the end-of-protection target. Round
  `max(0, ceil((target - tolerance) / pack_size))` packs. Safety stock
  is `normal_quantile(service_level) * sigma_daily * sqrt(lead + review)`.
  Repeated ordering handles each review or reorder-point check. The
  calibration option estimates daily `sigma` using the median nominal
  80% interval half-width divided by the standard normal 90th percentile.
  These assumptions are approximations for simulated inventory.
- Apply holding and shortage rates to the sums of positive and negative
  end-of-day units respectively. Add fixed cost per order. Fill rate is
  immediate units served divided by new demand. Cycle service is the
  fraction of simulated review windows without ending daily backlog.
  Sensitivity uses fixed demand multipliers. The budget allocates among
  no more than `4^7` discrete policy combinations. Decimal arithmetic
  preserves the spend cap and a small unit tolerance prevents false
  stockouts from float representation.
- Saving uses a request UUID to prevent duplicates. Submission persists
  a pending recommendation and an audit event together. A manager's
  decision obtains a row lock and adds the terminal audit event in the
  same transaction. The partial unique index protects the final decision
  even if requests race. `backend/api/v1/inventory.py` exposes these
  operations and `backend/recommendations.py` implements them.

## 9. Verify the operational boundaries

Trace [the schema](docs/DATABASE.md) and [the API contracts](docs/API.md).
Compare SQLAlchemy models with the Alembic history. `deploy/db_roles.py`
separates bootstrap, migration, request and worker roles. The worker can
insert new runs/points and activation events, without changing an old
point or reading account data. Publisher advisory locks serialize writes
of a batch. MLflow registration has its own lock, rechecks copied artifacts,
and tracks parameters and aggregate metrics. The PostgreSQL ledger
selects the serving version based on validation improvement and comparable
windows. A rollback appends a new ledger event.

Work back from a browser test to the API request and its database effect.
React holds filters, form inputs, read state and mutation feedback.
TypeScript describes the API response. ECharts renders theme-aware data
and zoom while an HTML table gives exact values. Vite bundles the app
and Vite or Nginx keeps requests same-origin. CSS tokens avoid independent
style changes across views, and browser tests cover mobile focus and
theme state. `backend/tests` checks numerical tolerances, immutable replay,
role isolation and real database transactions.

Docker image stages separate dependencies, API, offline jobs, web and the
demo edge. Runtime database files and Parquet are mounted volumes. Compose
orders bootstrap, migrations and seeding. The synthetic API checks its
expected data before serving. Prometheus polls normalized route and
database metrics. Grafana presents the metrics and timestamps. An
increase in historical drift is not a live error event. Check the
[runbook](docs/DEPLOYMENT.md) for restore, readiness and exact release
commands. The CI gates test code and scan images without publishing data
or deploying the application.

Trace the release boundary from `compose.demo.yaml` and `jobs/demo.py`
through `backend/deployment.py` and `deploy/check_db_roles.py`. A clean run
generates its own dataset, while a repeated run validates and reuses the
stored forecast. Then compare `deploy/check_publication.py` with
`deploy/scan_release.sh`. The first checks which paths may reach Git.
The second fails the build on high or critical findings in assembled images,
including inherited OS packages and modules embedded in the TLS binary.

## 10. A hands-on study sequence

Work through these in a disposable checkout or demo workspace. Start with
the [documentation index](docs/INDEX.md). Take notes on the requests and
tables before changing code.

| Lesson | Start in the code | Exercise or debugging task |
| --- | --- | --- |
| HTTP and the UI | `frontend/src/api.ts`, `Workspace.tsx`, `backend/api/v1/health.py` | Watch sign-in and forecast requests in the browser network panel. Follow the proxy and note how health and readiness differ. |
| PostgreSQL and permissions | `backend/models.py`, `deploy/db_roles.py`, `backend/recommendations.py` | Draw the transactions for submit and approve. Identify what writes together and which role owns each database operation. |
| Data engineering | `jobs/synthetic.py` (`seed`), `jobs/ingest.py`, `backend/data_integrity.py` | Compare the synthetic and M5 schemas. On a throwaway copy, alter Parquet and identify which integrity boundary rejects it. |
| Temporal evaluation | `jobs/advanced.py` (`compare`), `advanced_features.py` (`features`, `direct`) | Sketch the dates for one 28-day target. Identify the last legal training label and predict what happens if one future value is changed. |
| Metrics and uncertainty | `jobs/advanced_metrics.py` (`evaluate`, `conformal_width`) | Compute MAE, WAPE and one interval hit rate by hand for a tiny sparse example. Repeat with an all-zero actual series. |
| Inventory math | `backend/inventory.py`, `backend/multi_period.py` | Write a seven-day ledger of receipts, demand and end-of-day stock. Compare timing and costs for two policies with identical order quantity. |
| Publication and observability | `jobs/publish.py`, `jobs/registry.py` (`register`, `activate`), `backend/metrics.py` | Follow a published run to its API response and compare a retry with a new run. Locate the telemetry that proves publication happened. |

### Debugging prompts

- When the chart shows no forecast bars, compare the API dates and values.
  Determine whether the forecast is complete and zero, or whether data is
  missing. Then find the frontend branch responsible for the state.
- When approval fails, separate role, origin, validation and transaction
  errors. Use the API response and an isolated audit query before trying
  another request.
- When CI is red, identify the failed step and distinguish a regression
  from an unresolved gate. Correlate the scanned image and package before
  proposing an update.

### Interview questions

1. Why keep batch fitting out of FastAPI, and what operational complexity does that add?
2. Why separate tuning, model selection, calibration and evaluation? What is the cost of reusing a historical benchmark?
3. How can a model achieve nominal interval coverage and still be a weak forecast?
4. What database guarantees prevent two managers from recording different terminal decisions?
5. Why is deterministic stockout sensitivity different from a probability of stockout?
6. When is a model-registry rollback safe, and what remains immutable after it?
