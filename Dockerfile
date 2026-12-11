FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS api-deps
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade \
    libc6=2.41-12+deb13u6 libc-bin=2.41-12+deb13u6 libzstd1=1.5.7+dfsg-1+deb13u1 \
    libssl3t64=3.5.10-1~deb13u1 openssl=3.5.10-1~deb13u1 openssl-provider-legacy=3.5.10-1~deb13u1 \
    login.defs=1:4.17.4-2+deb13u1 passwd=1:4.17.4-2+deb13u1 && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt backend/requirements.txt
COPY constraints.txt .
RUN pip install --disable-pip-version-check -r backend/requirements.txt
RUN useradd --uid 10001 --create-home opspilot

FROM api-deps AS api
COPY backend/ backend/
COPY alembic.ini .
COPY deploy/db_roles.py deploy/check_db_roles.py deploy/
USER opspilot
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM api-deps AS jobs-deps
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1=14.2.0-19 && rm -rf /var/lib/apt/lists/*
COPY jobs/requirements.txt jobs/requirements.txt
RUN pip install --disable-pip-version-check --no-deps --index-url https://download.pytorch.org/whl/cpu 'torch==2.15.0' \
    && pip install --disable-pip-version-check -r jobs/requirements.txt

FROM jobs-deps AS jobs
RUN install -d -o opspilot -g opspilot /synthetic-demo
COPY backend/ backend/
COPY alembic.ini .
COPY jobs/ jobs/
USER opspilot
CMD ["python", "-m", "jobs.ingest"]

FROM jobs-deps AS advanced-deps
COPY jobs/requirements-advanced.txt jobs/requirements-advanced.txt
RUN pip install --disable-pip-version-check -r jobs/requirements-advanced.txt

FROM advanced-deps AS advanced
COPY backend/ backend/
COPY alembic.ini .
COPY jobs/ jobs/
USER opspilot
ENV MLFLOW_ENABLE_TELEMETRY=false
CMD ["python", "-m", "jobs.advanced", "--help"]

FROM node:24-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS frontend-build
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src/ ./src/
RUN npm run build

FROM nginx:stable-alpine@sha256:f0727776f9401cbf050049551a438f4a5343b007220b14c9432af54a0bb9a849 AS web
RUN apk add --no-cache busybox=1.37.0-r32 busybox-binsh=1.37.0-r32 ssl_client=1.37.0-r32
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=frontend-build /ui/dist /usr/share/nginx/html
EXPOSE 8080

# Keep the upstream Caddy version and apply the available Go dependency fixes.
FROM caddy:2.11.9-builder-alpine@sha256:eb9c50343f779a125fd9d5fc3fbafcde2bafb6d61454af0bdad174f3a4eb6ae6 AS demo-edge-build
RUN xcaddy build v2.11.9 --output /usr/bin/caddy \
    --replace golang.org/x/net=golang.org/x/net@v0.62.0 \
    --replace github.com/klauspost/compress=github.com/klauspost/compress@v1.20.2

FROM caddy:2-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 AS demo-edge
RUN apk add --no-cache busybox=1.37.0-r32 busybox-binsh=1.37.0-r32 ssl_client=1.37.0-r32 \
    libcrypto3=3.5.10-r0 libssl3=3.5.10-r0
COPY --from=demo-edge-build /usr/bin/caddy /usr/bin/caddy
COPY deploy/Caddyfile /etc/caddy/Caddyfile

FROM postgres:18-alpine@sha256:4239b4eefbca93fc6c8acc998198c6fdccfdf74d1c05f4aebf882998bdc01411 AS demo-postgres
# The upstream entrypoint uses gosu only to exec as the postgres user.
RUN apk add --no-cache libffi=3.8.3-r0 su-exec=0.3-r0 \
    && rm /usr/local/bin/gosu
RUN ln -s /sbin/su-exec /usr/local/bin/gosu \
    && test "$(gosu postgres id -un)" = postgres
