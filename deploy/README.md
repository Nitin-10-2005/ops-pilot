# Deployment and recovery runbook

OpsPilot has two independent Compose entry points. The private M5 workspace
uses `compose.yaml`. The proposed public demo uses `compose.demo.yaml` with
new PostgreSQL and asset volumes. Current image findings block public
deployment. See [release evidence](../RELEASE_AUDIT.md).

## Standalone synthetic demo

Use Docker Compose with a fresh project. Keep the credentials file outside
the source tree. This command creates four independent local credentials.
Start from the release checkout without copying any local `data/`, database
volumes, model files or environment files. The demo creates its own assets
from source and requires no M5 download.

```sh
umask 077
config="$HOME/.opspilot-demo.env"
if [ ! -e "$config" ]; then
  for role in POSTGRES MIGRATE API WORKER; do
    printf 'DEMO_%s_PASSWORD=%s\n' "$role" "$(openssl rand -hex 24)"
  done > "$config"
fi
docker compose --env-file "$config" -f compose.demo.yaml up -d --build --wait
docker compose --env-file "$config" -f compose.demo.yaml run --rm --no-deps migrate \
  python -m backend.manage analyst@example.com analyst
docker compose --env-file "$config" -f compose.demo.yaml run --rm --no-deps migrate \
  python -m backend.manage manager@example.com manager
curl -fsS http://127.0.0.1:8182/api/v1/ready
```

Open [the local demo](http://127.0.0.1:8182). Use the passwords entered at
the prompts. There are no default demo accounts. Bootstrap applies
least-privilege roles. The migration service enforces synthetic dataset
identity in PostgreSQL. The seed job generates 16 item–store series,
trains baseline models and publishes 1,344 forecast points. It replays
the same run on restart. The API checks provenance and Parquet integrity
at startup and mounts the synthetic volume read-only.

To verify replay in place, rerun the seed job. Its `forecast_publish`
record should report `"replayed": true` and 1,344 forecast points. Keep
the same Compose project and environment file for this check.

```sh
docker compose --env-file "$config" -f compose.demo.yaml run --rm --no-deps demo-seed
docker compose --env-file "$config" -f compose.demo.yaml exec -T api python -m deploy.check_db_roles
```

`DEMO_HTTP_PORT` and `DEMO_ORIGIN` must match when changing the loopback
port. Keep database owner and account credentials separate. Account
management uses `python -m backend.manage EMAIL --action reset`,
`disable`, or `enable` under the migration identity.

## HTTPS and staging after approval

Use `compose.demo.https.yaml` with the synthetic file only. The edge
binds loopback by default. For a private drill, set `DEMO_TLS_HOST=localhost`
and match `DEMO_ORIGIN` to the HTTPS URL. Export Caddy's local root CA from
its data directory and pass it explicitly to the test client. This keeps
the system trust store unchanged.

For approved public staging, set `DEMO_TLS_HOST` and `DEMO_ORIGIN` to the
same DNS host, use HTTPS on 443 and set `DEMO_ALLOW_PUBLIC=1`. Bind the
edge externally only after the security gate passes and the operator
authorizes deployment. Configure DNS, ports 80/443 and persistent Caddy
certificate storage. Keep PostgreSQL, FastAPI, scraping and administration
ports on private networks. Both hosted and local HTTPS require an exact
origin. Behind a shared reverse proxy, review login throttling because
Nginx sees one upstream address by default. Keep the application account
limit and configure verified client-address rate limiting at the edge
before an Internet launch.

For a small demonstration consider a 2–4 GiB Linux VPS with persistent disk
for PostgreSQL and off-host encrypted backups. The observed local API, web
and DB used about 134 MiB combined when idle. This is a snapshot, without
traffic or training load. One host has no failover. DigitalOcean Basic offers
several smaller plans. Hetzner Cost-Optimized is another option subject to
region and stock. Confirm current prices, backup cost, domain and tax before
selecting a service. [DigitalOcean](https://www.digitalocean.com/pricing/droplets) ·
[Hetzner](https://www.hetzner.com/cloud/cost-optimized/) ·
[Caddy HTTPS requirements](https://caddyserver.com/docs/automatic-https)

## Private M5 workspace

```sh
mkdir -p data/raw
docker compose up -d --build --wait
docker compose run --rm migrate python -m backend.manage analyst@example.com analyst
docker compose exec -T api python -m deploy.check_db_roles
docker compose --profile jobs build jobs
docker compose --profile jobs run --rm jobs python -m jobs.ingest --store CA_1 --items 64
```

Keep its database, accounts, MLflow and artifact path separate from the
demo. The application requires a loopback origin in private mode. The
custom Alpine PostgreSQL stage belongs to the synthetic stack. Existing
private PostgreSQL volumes use their original Bookworm image. Use logical
dump/restore for cross-image moves and verify collation-sensitive queries
before replacing a database. Follow the [private experiment commands](../README.md#opspilot-20-experiments)
and keep old artifacts available for rollback.

## Backup, restore and release gates

1. Pause offline publishing. Produce a custom format `pg_dump -Fc` of
   the database and an archive of its matching curated/model volume.
   For the private stack also back up MLflow SQLite and its artifacts
   with writers stopped. Encrypt the bundle, record both SHA-256 hashes,
   and keep a copy outside the machine. DB and app secrets should be in
   the deployment secret store, outside the database dump.
2. Rehearse in a fresh Compose project on different loopback ports.
   Start PostgreSQL alone, run `pg_restore --exit-on-error --no-owner
   --no-acl` into the empty demo database, and restore the dedicated asset
   volume with worker ownership. Start bootstrap, migrations, seed,
   API and web using the same database password as the new DB bootstrap.
3. Verify Alembic head and grants, artifact checksums, forecast dates and
   replay. Verify saved scenarios, approval audit history and HTTPS cookie.
   A readiness failure can be due to SQL, Alembic drift or missing demo
   data. Liveness should continue during the isolated DB interruption.
4. Record image digests, scan results, dataset and model run. Before
   any public deployment require passing GitHub checks and strict Trivy
   gates, reviewed code/publication rights, and an explicit deploy
   decision. Restore an older app image only if it supports the current
   schema. Rehearse migration and database rollback separately.

## Monitoring and dependency maintenance

Add `-f compose.monitoring.yaml --profile monitoring` to either Compose
entry point and provide an independent `OPSPILOT_GRAFANA_PASSWORD`.
Prometheus and Grafana remain on loopback. Docker Desktop node metrics
describe the Linux VM. The dashboard includes request rate, p95 latency,
memory, PostgreSQL connectivity, connections, DB size, rollbacks,
deadlocks, snapshot and published-run counts, and activation time.
Run creation time is labelled separately from observation date and actual
publication time. Structured logs complement metrics with successful
train, publish, and activation events.

CI runs unit and PostgreSQL tests, local integration checks, npm audit,
Playwright, the actual synthetic stack and strict Trivy scans. The workflow
contains no deployment step. Base images are digest-pinned and security
package versions are explicit. Rebuild on base-image updates. If an OS
mirror removes a pinned security package, refresh the pins against the
signed vendor repository, rebuild and rescan. Never bypass a failed pin or
an open high/critical scan to deploy.
