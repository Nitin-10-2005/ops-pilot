# Continuous integration and observability

```mermaid
flowchart LR
  Git["GitHub branch, pull request or tag"] --> Check["Lint, types, migrations, pytest and Playwright"]
  Check --> Build["Build and boot synthetic Compose stack"]
  Build --> Trivy["Strict HIGH and CRITICAL scan"]
  Trivy --> Result["Hosted check result"]
  API["API and database and pipeline metrics"] --> Prom["Prometheus"]
  Node["Local node exporter"] --> Prom
  Prom --> Graf["Grafana dashboard"]
```

The workflow uses pinned actions and runs a PostgreSQL service, dependency checks, separate synthetic databases, browser workflows and the synthetic Docker stack. The security gate exits nonzero for open high or critical findings. There is no deployment job.

Compose orders database initialization, migrations, seeding, API readiness and the web service. Prometheus scrapes bounded API route labels, PostgreSQL and publication signals exported by the API, plus node exporter infrastructure metrics. Grafana shows local service telemetry. Model and demand diagnostics describe historical observations. Docker Desktop system metrics describe its Linux VM.

[Workflow](../.github/workflows/ci.yml) · [Metrics source](../backend/metrics.py) · [Release scans](../RELEASE_AUDIT.md) · [Monitoring setup](DEPLOYMENT.md#monitoring-and-dependency-maintenance)
