from datetime import timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domain_errors import Conflict, NotFound
from backend.forecast_contract import HORIZON
from backend.models import ForecastPoint, ModelRun

Model = Literal["seasonal_naive", "lightgbm", "pytorch", "tsb", "xgboost", "gru"]


def forecast_window(db: Session, run_id: UUID, series_id: str, model: Model | None):
    run = db.get(ModelRun, run_id)
    if run is None:
        raise NotFound("Model run not found")
    model = model or run.selected_model
    rows = db.execute(
        select(ForecastPoint.target_date, ForecastPoint.units, ForecastPoint.lower, ForecastPoint.upper)
        .where(ForecastPoint.run_id == run_id, ForecastPoint.series_id == series_id, ForecastPoint.model == model)
        .order_by(ForecastPoint.target_date)
    ).all()
    if not rows:
        raise NotFound("Published forecast not found")
    expected = [run.origin + timedelta(days=offset) for offset in range(1, HORIZON + 1)]
    if [row.target_date for row in rows] != expected:
        raise Conflict("Published forecast does not cover 28 complete days")
    return run, model, [
        {"date": row.target_date, "units": row.units, "lower": row.lower, "upper": row.upper}
        for row in rows
    ]
