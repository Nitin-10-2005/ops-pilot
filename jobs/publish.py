import argparse
import json
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.db import data_dir, engine
from backend.models import Dataset, ForecastPoint, ModelRun
from jobs.estimators import ARTIFACTS, MODELS, ModelBundle
from backend.data_integrity import sha256
from jobs.forecasting import HORIZON, read_history
from jobs.train import FORMAT_VERSION
from jobs.telemetry import emit


def publish(run_id: UUID) -> int:
    with Session(engine()) as session:
        run = session.get(ModelRun, run_id)
        if run is None:
            raise ValueError("Unknown model run ID")
        dataset = session.get(Dataset, run.dataset_id)
        directory = data_dir() / "models" / str(run_id)
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        if manifest != run.manifest or manifest.get("format_version") != FORMAT_VERSION:
            raise ValueError("Model bundle metadata mismatch or unsupported format")
        if set(manifest["artifacts"]) != set(ARTIFACTS.values()):
            raise ValueError("Missing or unexpected model artifacts")
        for name, checksum in manifest["artifacts"].items():
            if sha256(directory / name) != checksum:
                raise ValueError(f"Model artifact failed checksum verification: {name}")
        if manifest["dataset_sha256"] != dataset.manifest["parquet_sha256"]:
            raise ValueError("Model bundle references a different dataset snapshot")
        history = read_history(
            data_dir() / "curated" / f"{run.dataset_id}.parquet", manifest["dataset_sha256"]
        )
        if run.origin != history.dates[-1] or manifest["horizon"] != HORIZON:
            raise ValueError("Model bundle origin or horizon mismatch")
        predictions = ModelBundle.load(directory).predict(history.units)
        rows = [
            {
                "run_id": run.id, "dataset_id": run.dataset_id, "model": model, "series_id": series_id,
                "target_date": run.origin + timedelta(days=offset + 1),
                "units": float(predictions[model][index, offset]),
            }
            for model in MODELS
            for index, series_id in enumerate(history.series)
            for offset in range(HORIZON)
        ]

    return persist_forecasts(run_id, rows)


def persist_forecasts(run_id: UUID, rows: list[dict]) -> int:
    def keyed(points):
        return {
            (point["dataset_id"], point["model"], point["series_id"], point["target_date"]):
            (point["units"], point.get("lower"), point.get("upper"))
            for point in points
        }

    expected = keyed(rows)
    with engine().begin() as connection:
        # Serialize publishers for this immutable run without requiring table UPDATE privileges.
        lock = int.from_bytes(run_id.bytes[:8], "big", signed=True)
        connection.execute(select(func.pg_advisory_xact_lock(lock)))
        statement = select(ForecastPoint.__table__).where(ForecastPoint.run_id == run_id)
        existing = connection.execute(statement).mappings().all()
        if existing:
            if keyed(existing) != expected:
                raise RuntimeError("Stored forecasts differ from the model bundle. Publish a new run or repair explicitly.")
        elif rows:
            connection.execute(insert(ForecastPoint), rows)
    emit("forecast_publish", run_id=str(run_id), points=len(rows), replayed=bool(existing))
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish a model version's 28-day batch forecasts.")
    parser.add_argument("run_id", type=UUID)
    args = parser.parse_args()
    print(f"{args.run_id} {publish(args.run_id)} forecast rows")


if __name__ == "__main__":
    main()
