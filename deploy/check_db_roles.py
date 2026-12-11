"""Verify the Docker database roles through the API's runtime connection."""
from sqlalchemy import text

from backend.db import engine


def main() -> None:
    with engine().connect() as db:
        actor = db.scalar(text("SELECT current_user"))
        assert actor == "opspilot_api", actor
        privileged = db.scalar(text("""
            SELECT count(*) FROM pg_roles
            WHERE rolname IN ('opspilot_api', 'opspilot_worker', 'opspilot_migrate')
            AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls OR rolreplication)
        """))
        assert privileged == 0
        checks = [
            ("opspilot_api", "audit_events", "INSERT", True),
            ("opspilot_api", "audit_events", "UPDATE", False),
            ("opspilot_api", "audit_events", "DELETE", False),
            ("opspilot_api", "accounts", "UPDATE", False),
            ("opspilot_api", "forecast_points", "INSERT", False),
            ("opspilot_worker", "forecast_points", "INSERT", True),
            ("opspilot_worker", "forecast_points", "UPDATE", False),
            ("opspilot_worker", "accounts", "SELECT", False),
        ]
        for role, table, privilege, expected in checks:
            granted = db.scalar(
                text("SELECT has_table_privilege(:role, :table, :privilege)"),
                {"role": role, "table": table, "privilege": privilege},
            )
            assert granted == expected, (role, table, privilege, granted)
        for role in ("opspilot_api", "opspilot_worker"):
            assert not db.scalar(
                text("SELECT has_schema_privilege(:role, 'public', 'CREATE')"), {"role": role}
            )
    print("Docker database privilege checks passed")


if __name__ == "__main__":
    main()
