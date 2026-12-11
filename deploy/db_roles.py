"""Bootstrap local database identities, then apply table grants as the migration owner."""
import os
import sys

import psycopg
from psycopg import sql

from backend.deployment import DEMO_DATASET_ID, require_demo_location, synthetic_mode

ROLES = {
    "opspilot_migrate": "OPSPILOT_MIGRATE_PASSWORD",
    "opspilot_api": "OPSPILOT_API_PASSWORD",
    "opspilot_worker": "OPSPILOT_WORKER_PASSWORD",
}


def connect(user: str, password: str):
    return psycopg.connect(host="postgres", dbname=os.environ.get("OPSPILOT_DATABASE_NAME", "opspilot"), user=user, password=password)


def bootstrap() -> None:
    if synthetic_mode():
        credentials = [os.environ[name] for name in ("POSTGRES_PASSWORD", *ROLES.values())]
        if any(len(password) < 24 for password in credentials) or len(set(credentials)) != len(credentials):
            raise ValueError("Synthetic demo database passwords must be distinct and at least 24 characters")
    with connect("opspilot", os.environ["POSTGRES_PASSWORD"]) as db:
        for role, variable in ROLES.items():
            exists = db.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
            if not exists:
                db.execute(sql.SQL("CREATE ROLE {}").format(sql.Identifier(role)))
            db.execute(sql.SQL(
                "ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
            ).format(sql.Identifier(role), sql.Literal(os.environ[variable])))
        db.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        db.execute("GRANT USAGE, CREATE ON SCHEMA public TO opspilot_migrate")
        db.execute("GRANT USAGE ON SCHEMA public TO opspilot_api, opspilot_worker")
        # Transfer only OpsPilot tables on upgrades from the original demo volume.
        tables = db.execute("""
            SELECT tablename FROM pg_tables WHERE schemaname = 'public'
            AND tableowner <> 'opspilot_migrate' AND tablename = ANY(%s)
        """, ([
            "alembic_version", "accounts", "login_sessions", "datasets", "series", "model_runs",
            "forecast_points", "recommendations", "audit_events", "saved_scenarios", "login_limits",
            "model_activations",
        ],)).fetchall()
        for (table,) in tables:
            db.execute(sql.SQL("ALTER TABLE public.{} OWNER TO opspilot_migrate").format(sql.Identifier(table)))


def grant() -> None:
    with connect("opspilot_migrate", os.environ["OPSPILOT_DATABASE_PASSWORD"]) as db:
        if synthetic_mode():
            require_demo_location()
            # Validates existing rows and prevents future writes of any other dataset.
            db.execute("ALTER TABLE datasets DROP CONSTRAINT IF EXISTS synthetic_dataset_only")
            db.execute(sql.SQL("ALTER TABLE datasets ADD CONSTRAINT synthetic_dataset_only CHECK (id = {})")
                       .format(sql.Literal(DEMO_DATASET_ID)))
        db.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, opspilot_api, opspilot_worker")
        db.execute("""
            GRANT SELECT ON alembic_version, datasets, series, model_runs, forecast_points,
                accounts, login_sessions, recommendations, audit_events, saved_scenarios, model_activations TO opspilot_api;
            GRANT INSERT, DELETE ON login_sessions TO opspilot_api;
            GRANT SELECT, INSERT, UPDATE, DELETE ON login_limits TO opspilot_api;
            GRANT INSERT ON recommendations, audit_events, saved_scenarios TO opspilot_api;
            GRANT UPDATE (status) ON recommendations TO opspilot_api;
            GRANT SELECT, INSERT ON datasets, series, model_runs, forecast_points TO opspilot_worker;
            GRANT SELECT, INSERT ON model_activations TO opspilot_worker;
        """)


if __name__ == "__main__":
    {"bootstrap": bootstrap, "grant": grant}[sys.argv[1]]()
