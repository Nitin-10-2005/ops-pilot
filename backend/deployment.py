"""Isolation rules for the standalone synthetic demo."""
import os
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.engine import Connection, make_url

from backend.data_integrity import verify_snapshot
from backend.db import data_dir, database_url
from backend.models import Dataset, ForecastPoint

DEMO_DATASET_ID = sha256(b"opspilot-independent-demo-v1").hexdigest()


def synthetic_mode() -> bool:
    value = os.environ.get("OPSPILOT_MODE", "private")
    if value not in {"private", "synthetic-demo"}:
        raise ValueError("Unknown OpsPilot deployment mode")
    return value == "synthetic-demo"


def require_demo_location() -> None:
    if make_url(database_url()).database != "opspilot_demo" or data_dir().name != "synthetic-demo":
        raise ValueError("Synthetic demo requires the isolated opspilot_demo database and synthetic-demo directory")


def verify_demo(connection: Connection, *, verify_file: bool = False) -> None:
    require_demo_location()
    datasets = connection.execute(select(Dataset.id, Dataset.manifest)).all()
    if len(datasets) != 1 or datasets[0].id != DEMO_DATASET_ID or datasets[0].manifest.get("provenance") != "independent":
        raise ValueError("Demo database must contain only the independent synthetic dataset")
    if connection.scalar(select(ForecastPoint.run_id).where(ForecastPoint.dataset_id == DEMO_DATASET_ID).limit(1)) is None:
        raise ValueError("Demo batch has not been published")
    if verify_file:
        verify_snapshot(data_dir() / "curated" / f"{DEMO_DATASET_ID}.parquet", datasets[0].manifest["parquet_sha256"])
