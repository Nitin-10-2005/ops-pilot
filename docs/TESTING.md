# Testing

Use disposable databases. The release checkpoint records the exact verified counts and scan status in [RELEASE_AUDIT.md](../RELEASE_AUDIT.md).

## Backend and frontend

Set `TEST_DATABASE_URL` and `DATABASE_URL` to the same dedicated, empty PostgreSQL test database. The integration fixture skips when the test URL is absent. Migrate before running the suite.

```sh
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m alembic check
.venv/bin/python -m pytest -q
npm ci --prefix frontend
npm run lint --prefix frontend
npm run typecheck --prefix frontend
npm run build --prefix frontend
```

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
See [the deployment runbook](DEPLOYMENT.md) for Docker job commands, cloud
configuration, and deployment verification.

The [standalone test](../frontend/tests/demo.spec.ts) signs in separately as analyst and manager, publishes a decision and checks audit ordering. It needs the isolated demo URL and the disposable password via `OPSPILOT_DEMO_E2E_PASSWORD`. The expanded M5 workflows require the separate private preview. Keep traces and captures from that preview in ignored storage.
