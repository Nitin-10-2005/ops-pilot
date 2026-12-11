"""Database and persisted pipeline measurements for the internal scrape endpoint."""
from prometheus_client import CollectorRegistry, REGISTRY, generate_latest
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.db import engine


def exposition() -> bytes:
    return generate_latest(REGISTRY) + generate_latest(database_registry)


class DatabaseCollector:
    def collect(self):
        try:
            with engine().connect() as db:
                db.execute(text("SET LOCAL statement_timeout = '1500ms'"))
                stats = db.execute(text("""
                    SELECT numbackends, xact_commit, xact_rollback, deadlocks,
                           pg_database_size(current_database()) AS bytes
                    FROM pg_stat_database WHERE datname = current_database()
                """)).one()
                pipeline = db.execute(text("""
                    SELECT
                        (SELECT count(*) FROM datasets) AS datasets,
                        (SELECT count(*) FROM model_runs r WHERE EXISTS
                            (SELECT 1 FROM forecast_points p WHERE p.run_id = r.id)) AS published,
                        (SELECT max(created_at) FROM model_runs r WHERE EXISTS
                            (SELECT 1 FROM forecast_points p WHERE p.run_id = r.id)) AS latest_run,
                        (SELECT max(created_at) FROM model_activations) AS latest_activation
                """)).one()
        except (ValueError, SQLAlchemyError):
            yield GaugeMetricFamily("opspilot_db_query_up", "OpsPilot database telemetry query succeeded", value=0)
            return

        yield GaugeMetricFamily("opspilot_db_query_up", "OpsPilot database telemetry query succeeded", value=1)
        yield GaugeMetricFamily("opspilot_db_connections", "Connections to this PostgreSQL database", value=stats.numbackends)
        yield GaugeMetricFamily("opspilot_db_size_bytes", "Size of this PostgreSQL database", value=stats.bytes)
        yield CounterMetricFamily("opspilot_db_commits", "Database commits since statistics reset", value=stats.xact_commit)
        yield CounterMetricFamily("opspilot_db_rollbacks", "Database rollbacks since statistics reset", value=stats.xact_rollback)
        yield CounterMetricFamily("opspilot_db_deadlocks", "Database deadlocks since statistics reset", value=stats.deadlocks)
        yield GaugeMetricFamily("opspilot_pipeline_datasets", "Registered dataset snapshots", value=pipeline.datasets)
        yield GaugeMetricFamily("opspilot_pipeline_published_runs", "Runs with persisted forecasts", value=pipeline.published)
        if pipeline.latest_run is not None:
            yield GaugeMetricFamily("opspilot_pipeline_latest_run_created_timestamp_seconds",
                                    "Creation time of newest run with forecasts, not observation or publish time",
                                    value=pipeline.latest_run.timestamp())
        if pipeline.latest_activation is not None:
            yield GaugeMetricFamily("opspilot_pipeline_latest_activation_timestamp_seconds",
                                    "Timestamp of last promotion or rollback",
                                    value=pipeline.latest_activation.timestamp())


database_registry = CollectorRegistry()
database_registry.register(DatabaseCollector())
