"""Generate independent demo sales in a dedicated local database."""
import argparse
from datetime import date, timedelta

import duckdb
import numpy as np
import pandas as pd
from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.data_integrity import sha256
from backend.db import data_dir, engine
from backend.deployment import DEMO_DATASET_ID as DATASET_ID, require_demo_location
from backend.models import Dataset, Series


def seed() -> str:
    require_demo_location()
    destination = data_dir()
    with Session(engine()) as db, db.begin():
        db.execute(select(func.pg_advisory_xact_lock(2202201)))
        if db.scalar(select(exists().where(Dataset.id != DATASET_ID))):
            raise ValueError("The demo database contains a different dataset")
        target = destination / "curated" / f"{DATASET_ID}.parquet"
        existing = db.get(Dataset, DATASET_ID)
        if existing:
            if sha256(target) != existing.manifest["parquet_sha256"]:
                raise ValueError("Demo data failed checksum verification")
            return DATASET_ID
        target.parent.mkdir(parents=True, exist_ok=True)
        first = date(2024, 1, 1)
        days = [first + timedelta(days=index) for index in range(420)]
        items = []
        rows = []
        rng = np.random.default_rng(2026)
        for store in ("DEMO_NORTH", "DEMO_SOUTH"):
            for index in range(8):
                item = f"DEMO_{index + 1:02}"
                series = f"{item}_{store}"
                items.append(dict(dataset_id=DATASET_ID, id=series, item_id=item, store_id=store,
                                  department_id="DEMO", category_id="INDEPENDENT", state_id="DEMO"))
                for day in days:
                    rate = (.3 + index * .7) * (1.5 if day.weekday() >= 5 else 1)
                    rows.append((series, day, int(rng.poisson(rate))))
        frame = pd.DataFrame(rows, columns=["series_id", "date", "units"])
        with duckdb.connect() as connection:
            connection.register("demo", frame)
            connection.table("demo").write_parquet(str(target), compression="zstd")
        db.execute(insert(Dataset).values(
            id=DATASET_ID, store_id="Independent demo", series_count=len(items), row_count=len(rows),
            first_date=first, last_date=days[-1],
            manifest={"source": "Independently generated synthetic demo", "provenance": "independent",
                      "seed": 2026, "parquet_sha256": sha256(target)},
        ))
        db.execute(insert(Series), items)
    return DATASET_ID


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(seed())
