# Local development

The [standalone synthetic demo](DEPLOYMENT.md#standalone-synthetic-demo) is the quickest way to use the application. These instructions describe the development environment.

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

## Development database

Set `DATABASE_URL` to your PostgreSQL connection using the `postgresql+psycopg`
scheme. See `.env.example` for the variable names. Export the values in the
shell that starts the API and jobs. Create an empty OpsPilot database and run
`.venv/bin/alembic upgrade head`. `GET /api/v1/ready` checks database access
and the expected migration revision. API liveness is independent of PostgreSQL.
