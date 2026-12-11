"""Populate an isolated browser-test database. No release data is fabricated."""
import argparse
import os
from datetime import date, timedelta
from uuid import UUID, uuid4

import duckdb
from sqlalchemy import insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.db import data_dir, engine
from backend.data_integrity import sha256
from backend.models import Account, Dataset, ForecastPoint, ModelRun, Series
from backend.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounts-only", action="store_true")
    args = parser.parse_args()
    url = os.environ["TEST_DATABASE_URL"]
    if make_url(url).database not in {"opspilot_browser", "opspilot_test"}:
        parser.error("Use the dedicated opspilot_browser or opspilot_test database")
    os.environ["DATABASE_URL"] = url
    password = hash_password("browser-fixture-password")
    with Session(engine()) as session, session.begin():
        for role in ("analyst", "manager"):
            session.execute(
                pg_insert(Account).values(
                    id=uuid4(), email=f"{role}@example.invalid", role=role, password_hash=password
                ).on_conflict_do_nothing()
            )
        if not args.accounts_only:
            fixture_forecast(session)


def fixture_forecast(session: Session) -> None:
    dataset_id = "1" * 64
    run_id = UUID("f3844d00-0782-4ff8-8825-795963093491")
    series_id = "FIXTURE_CA_1"
    origin = date(2016, 5, 22)
    first = origin - timedelta(days=55)
    directory = data_dir() / "curated"
    directory.mkdir(parents=True, exist_ok=True)
    snapshot = directory / f"{dataset_id}.parquet"
    with duckdb.connect() as connection:
        history = connection.sql(
            """
            SELECT ? AS series_id, (?::DATE + i::INTEGER) AS date, 2 AS units
            FROM range(56) dates(i)
            """,
            params=[series_id, first],
        )
        history.write_parquet(str(snapshot))
    if session.get(Dataset, dataset_id):
        return
    session.add(Dataset(
        id=dataset_id, store_id="CA_1", series_count=1, row_count=56, first_date=first,
        last_date=origin, manifest={"source": "Synthetic test fixture", "parquet_sha256": sha256(snapshot)},
    ))
    session.flush()
    session.add(Series(
        dataset_id=dataset_id, id=series_id, item_id="FIXTURE", store_id="CA_1",
        department_id="TEST", category_id="TEST", state_id="CA",
    ))
    models = ("seasonal_naive", "lightgbm", "pytorch")
    session.add(ModelRun(
        id=run_id, dataset_id=dataset_id, origin=origin, selected_model="seasonal_naive",
        manifest={"comparison": {
            "mean_validation_mae": dict.fromkeys(models, 0),
            "holdout": {
                "from": "2016-04-25", "through": "2016-05-22",
                "metrics": dict.fromkeys(models, {"mae": 0, "rmse": 0, "wape": 0, "observations": 28}),
            },
        }},
    ))
    session.flush()
    session.execute(insert(ForecastPoint), [
        {
            "dataset_id": dataset_id, "run_id": run_id, "series_id": series_id, "model": model,
            "target_date": origin + timedelta(days=day), "units": 0.0 if model == "lightgbm" else 2.0,
        }
        for model in models for day in range(1, 29)
    ])


if __name__ == "__main__":
    main()
