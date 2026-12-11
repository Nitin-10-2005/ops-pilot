from datetime import timedelta
from uuid import UUID

import duckdb
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import exists, select

from backend.data_integrity import verify_snapshot
from backend.db import data_dir
from backend.forecast_data import Model, forecast_window
from backend.models import Dataset, ForecastPoint, ModelActivation, ModelRun, Series
from backend.security import Actor, Db

router = APIRouter(prefix="/forecasts", tags=["forecasts"])


@router.get("/runs")
def runs(db: Db, account: Actor):
    latest_activation = (
        select(ModelActivation.run_id).where(ModelActivation.dataset_id == ModelRun.dataset_id)
        .order_by(ModelActivation.created_at.desc(), ModelActivation.id.desc()).limit(1)
        .correlate(ModelRun).scalar_subquery()
    )
    active = (ModelRun.id == latest_activation).label("active")
    rows = db.execute(
        select(ModelRun, Dataset, active)
        .join(Dataset, ModelRun.dataset_id == Dataset.id)
        .where(exists().where(ForecastPoint.run_id == ModelRun.id))
        .order_by(active.desc().nulls_last(), ModelRun.created_at.desc(), ModelRun.id)
        .limit(25)
    ).all()
    return [
        {
            "id": run.id,
            "dataset_id": dataset.id,
            "origin": run.origin,
            "selected_model": run.selected_model,
            "comparison": {
                "mean_validation_mae": run.manifest["comparison"].get("mean_validation_mae", {}),
                "holdout": {key: value for key, value in run.manifest["comparison"].get("holdout", {}).items()
                            if key != "diagnostics"},
            },
            "models": list(run.manifest["comparison"].get("mean_validation_mae", {})),
            "active": bool(is_active),
            "profile": run.manifest.get("profile", "baseline"),
            "store_id": dataset.store_id,
            "series_count": dataset.series_count,
            "observation_count": dataset.row_count,
            "source": dataset.manifest["source"],
        }
        for run, dataset, is_active in rows
    ]


@router.get("/{run_id}/series")
def series(run_id: UUID, db: Db, account: Actor):
    run = db.get(ModelRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Model run not found")
    entries = db.execute(
        select(Series.id, Series.item_id, Series.store_id, Series.category_id, Series.state_id)
        .where(Series.dataset_id == run.dataset_id)
        .order_by(Series.item_id)
    ).mappings()
    return [dict(entry) for entry in entries]


@router.get("/{run_id}/series/{series_id}")
def points(
    run_id: UUID, series_id: str, db: Db, account: Actor,
    model: Model | None = None, history_days: int = Query(default=56, ge=1, le=365),
):
    run, model, forecasts = forecast_window(db, run_id, series_id, model)
    path = data_dir() / "curated" / f"{run.dataset_id}.parquet"
    dataset = db.get(Dataset, run.dataset_id)
    try:
        verify_snapshot(path, dataset.manifest.get("parquet_sha256"))
        with duckdb.connect(config={"threads": 1, "memory_limit": "256MB"}) as connection:
            history = connection.execute(
                """
                SELECT date, units FROM read_parquet(?)
                WHERE series_id = ? AND date > ? AND date <= ? ORDER BY date
                """,
                [str(path), series_id, run.origin - timedelta(days=history_days), run.origin],
            ).fetchall()
    except (OSError, ValueError, duckdb.Error):
        raise HTTPException(status_code=503, detail="Observed sales could not be verified") from None
    expected_days = min(history_days, (run.origin - dataset.first_date).days + 1)
    expected = [run.origin - timedelta(days=offset) for offset in range(expected_days - 1, -1, -1)]
    if [day for day, _ in history] != expected:
        raise HTTPException(status_code=503, detail="Observed sales window is incomplete")
    diagnostics = run.manifest.get("comparison", {}).get("holdout", {}).get("diagnostics", {}).get(model)
    return {
        "origin": run.origin,
        "model": model,
        "source": dataset.manifest["source"],
        "diagnostics": {
            "product": diagnostics["by_product"].get(series_id),
            "by_horizon": diagnostics["by_horizon"],
        } if diagnostics else None,
        "observed": [{"date": day, "units": units} for day, units in history],
        "forecast": forecasts,
    }
