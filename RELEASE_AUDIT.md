# OpsPilot 2.2 release evidence

Status recorded at the December 11, 2026 release-candidate checkpoint. The
standalone synthetic demo is functional on loopback. Public release is
blocked by the strict container vulnerability gate.

## Completion matrix

| Requirement | Status | Evidence |
| --- | --- | --- |
| Final UI and 2.1 workflow preservation | **Verified** | Twelve Playwright workflows passed across fixed fixtures, an isolated private replay, and the standalone synthetic demo. The added regression delays product loading and verifies that scenario input becomes available only after product selection is established. |
| Forecast methodology audit | **Verified** | Reviewed data selection, origin-indexed features, fold roles, the bounded Optuna grid, gain-based explanation and nominal interval scoring. Checked the existing leakage regression and artifact contracts. Existing model outputs were preserved. See [experiment methodology](docs/EXPERIMENTS.md). |
| MLflow tracking, publication, promotion and rollback | **Verified** | Real historical bundle replay and repeat registration succeeded in an isolated private store. A PostgreSQL test uses controlled validation scores, actual MLflow artifacts and real forecast writes to verify two promotions, rollback and tamper rejection. |
| Forecast monitoring | **Partially implemented** | Historical drift and model error are labelled as historical. Prometheus includes pipeline inventory and timestamps. Live forecasting accuracy and live drift alerts require a new feed and deployment monitoring policy. |
| Application, PostgreSQL and pipeline observability | **Verified** | Prometheus scraped the API and infrastructure targets. Database collector reported a successful connection and one published synthetic run. Grafana provisioned 12 panels. HTTP route and successful pipeline event logs were checked. |
| Migration, backup, restore and HTTPS | **Verified locally** | Alembic checks passed. A logical restore retained 1,344 forecast points, one saved scenario, one approved recommendation and both audit events. Replayed the restored forecast and checked the local CA chain and Secure host-only cookie. With PostgreSQL stopped, liveness returned 200 and readiness returned 503. Readiness returned 200 after recovery. |
| Independent demo and M5 separation | **Verified locally** | Fresh isolated volumes, one independent dataset with 16 item–store series and 6,720 observations, then 1,344 forecasts. A database constraint rejected a deliberately foreign dataset. The serving image contained no Parquet, model weight or CSV files, and the data volume was read-only. |
| Code publication preparation | **Verified locally** | Source-only build context, Git path check, redacted Gitleaks scan and synthetic-only release screenshots. Private data and experiment details are ignored. M5 redistribution rights remain unverified. |
| Dependency reproducibility and automated gates | **Partially implemented** | npm lock and audit, Python constraints and dependency checks, digested base images, explicitly pinned OS upgrades, and pinned CI actions. API, web, demo, PostgreSQL, edge and optional advanced targets built on ARM64. Hosted Linux functional checks passed. Rebuild against future package mirrors remains unverified. |
| Production configuration and affordable hosting | **Partially implemented** | Standalone Compose and TLS edge, no default accounts, unique required DB credentials, recovery procedure and provider options. Cloud DNS, public ACME, sustained load, off-host backup protection and edge client-address throttling remain unverified. |
| Additional model families and live data | **Deferred** | Additional model breadth would not close the known evidence gaps. A fresh later evaluation period is needed for claims about current performance. |
| Public deployment and M5 redistribution | **Blocked** | The release gate fails on API, synthetic seed worker and HTTPS edge findings. M5 permission remains unverified. Deployment and purchases require separate approval. |

## Security scan

Trivy 0.77.0 ran on locally built ARM64 images with a refreshed database.
Counts are findings per image, including repeated OS source packages.
The gate uses `HIGH,CRITICAL` and fails when any are reported.

| Image | Critical | High | Result |
| --- | ---: | ---: | --- |
| API | 0 | 47 | Fails. Nine of the 56 prior API findings were remediated. |
| Web | 0 | 0 | Passes. All 13 prior web findings were remediated. |
| Synthetic seed worker | 0 | 47 | Fails on the same Debian package set as the API. |
| Synthetic PostgreSQL | 0 | 0 | Passes after moving to a pinned PostgreSQL 18 Alpine image and replacing the vulnerable Go privilege-drop helper with Alpine's packaged native helper. The existing private database image stays separate. |
| HTTPS edge | 0 | 1 | Fails on Caddy's embedded go-jose/v3. |

The remaining API/worker highs are 36 util-linux package findings,
three SQLite findings, four ncurses findings, two systemd-family findings,
and one each for libacl and perl-base. The scan reports no fixed Debian
package for them. The current Debian package mirrors offered no further
upgrades for the release API image. Track them by source package:

| Debian source | Open CVEs |
| --- | --- |
| util-linux | CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410 |
| SQLite | CVE-2026-119373, CVE-2026-119374, CVE-2026-119379 |
| ncurses | CVE-2025-69720 |
| systemd | CVE-2026-16742 |
| acl | CVE-2026-54369 |
| perl | CVE-2026-9538 |

The Caddy 2.11.9 rebuild embeds x/net 0.62.0 and compress 1.20.2.
The refreshed scan confirms the fixes for CVE-2026-78661 and
CVE-2026-116591. CVE-2026-116587 remains in go-jose/v3 3.0.5, the
latest available v3 version at this checkpoint. The gate remains strict.

ECharts was updated to 6.1.0 and the production npm audit reported zero
vulnerabilities. [ECharts advisory](https://github.com/advisories/GHSA-fgmj-fm8m-jvvx)
The raw local scans are under ignored `data/v2.2-qa/scans/`.
The scope is the synthetic deployment and its seed job. The optional
monitoring images and the older private PostgreSQL stack are outside the
public demo image set.

## Local check results

- PostgreSQL-backed `python -m pytest -q` passed 27 tests in 12.45 s
  using the Python 3.12 Linux test image and a fresh database.
- Playwright passed seven browser-fixture tests (7.5 s), four private
  forecast tests (6.2 s), and one standalone demo test (2.5 s).
- A source-only export and fresh Docker volumes started the independent
  demo without local data or credentials. Seed replay logged 1,344 points
  and `replayed: true`. Database role checks passed. Nginx returned 404
  for `/metrics` and HTTPS readiness and HSTS were checked on loopback.
- Docker TypeScript/Vite build, frontend lint, scoped Ruff and MyPy checks,
  Alembic checks, runtime `pip check`, and the publication-path check passed.
- Idle snapshot at local development load used approximately 86 MiB API,
  9 MiB web, 39 MiB database, 23 MiB Prometheus and 108 MiB Grafana memory.
  This is not a load test. Versions and limits are documented in
  [the runbook](docs/DEPLOYMENT.md).

External exposure requires a passing hosted security gate, a new scan
with zero high or critical findings, and authorized staging verification.

Both [hosted main](https://github.com/Nitin-10-2005/opspilot/actions/runs/48782215275) and [hosted tag](https://github.com/Nitin-10-2005/opspilot/actions/runs/48783778369) runs passed the functional checks and failed only at Trivy, with the same counts as the table above. The later [portfolio gallery](docs/SHOWCASE.md) contains independent synthetic captures.
