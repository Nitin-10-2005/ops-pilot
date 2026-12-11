from statistics import NormalDist, median
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.domain_errors import Conflict, Forbidden, InvalidScenario, NotFound
from backend.forecast_data import Model, forecast_window
from backend.inventory import Assumptions, calculate
from backend.models import Account, AuditEvent, Recommendation, SavedScenario
from backend.multi_period import compare

DecisionStatus = Literal["approved", "rejected"]


def simulate(db: Session, run_id: UUID, series_id: str, model: Model | None, assumptions: Assumptions):
    run, model, points = forecast_window(db, run_id, series_id, model)
    forecast = [point["units"] for point in points]
    if assumptions.multi_period:
        widths = run.manifest.get("interval", {}).get("widths", {}).get(model)
        if assumptions.use_forecast_error and not widths:
            raise InvalidScenario("This model run does not have a forecast error estimate")
        error = median(widths) / NormalDist().inv_cdf(.9) if assumptions.use_forecast_error else assumptions.daily_error_sd
        outcome = compare(forecast, assumptions, error)
        outcome["error_source"] = "historical validation residuals" if assumptions.use_forecast_error else "manual assumption"
    else:
        outcome = calculate(forecast, assumptions)
    outcome["dates"] = [point["date"].isoformat() for point in points]
    outcome["forecast_origin"] = run.origin.isoformat()
    return run, model, outcome


def submit(
    db: Session, account: Account, request_id: UUID,
    run_id: UUID, series_id: str, model: Model | None, assumptions: Assumptions,
) -> Recommendation:
    run, model, outcome = simulate(db, run_id, series_id, model, assumptions)
    if outcome["quantity"] == 0:
        raise InvalidScenario("This scenario does not recommend an order")
    values = dict(
        id=request_id, author_id=account.id, run_id=run.id, dataset_id=run.dataset_id,
        series_id=series_id, model=model, quantity=outcome["quantity"], status="pending",
        assumptions=assumptions.model_dump(), outcome=outcome,
    )
    created = db.scalar(
        insert(Recommendation).values(values).on_conflict_do_nothing().returning(Recommendation.id)
    )
    row = db.get(Recommendation, request_id)
    if created:
        db.add(AuditEvent(id=uuid4(), recommendation_id=row.id, actor_id=account.id, action="submitted"))
    elif not matches_request(row, values):
        raise Conflict("Submission ID is already in use")
    db.commit()
    return row


def matches_request(row: Recommendation | SavedScenario, values: dict) -> bool:
    keys = ("author_id", "run_id", "series_id", "model")
    return all(getattr(row, key) == values[key] for key in keys) and (
        Assumptions.model_validate(row.assumptions).model_dump() == values["assumptions"]
    )


def save_scenario(
    db: Session, account: Account, request_id: UUID,
    run_id: UUID, series_id: str, model: Model | None, assumptions: Assumptions,
) -> SavedScenario:
    run, model, outcome = simulate(db, run_id, series_id, model, assumptions)
    values = dict(
        id=request_id, author_id=account.id, run_id=run.id, dataset_id=run.dataset_id,
        series_id=series_id, model=model, assumptions=assumptions.model_dump(), outcome=outcome,
    )
    db.execute(insert(SavedScenario).values(values).on_conflict_do_nothing())
    row = db.get(SavedScenario, request_id)
    if not matches_request(row, values):
        raise Conflict("Scenario ID is already in use")
    db.commit()
    return row


def saved_scenarios(db: Session, account: Account, offset: int):
    query = select(SavedScenario).where(SavedScenario.author_id == account.id)
    return db.scalars(query.order_by(SavedScenario.created_at.desc(), SavedScenario.id).offset(offset).limit(25))


def visible_recommendations(
    db: Session, account: Account, offset: int, limit: int, pending: bool,
    search: str = "", oldest_first: bool = False,
):
    query = select(Recommendation)
    if account.role != "manager":
        query = query.where(Recommendation.author_id == account.id)
    if pending:
        query = query.where(Recommendation.status == "pending")
    if search.strip():
        query = query.where(Recommendation.series_id.icontains(search.strip(), autoescape=True))
    order = Recommendation.created_at.asc() if oldest_first else Recommendation.created_at.desc()
    return db.scalars(query.order_by(
        (Recommendation.status == "pending").desc(), order, Recommendation.id
    ).offset(offset).limit(limit))


def recommendation_history(db: Session, account: Account, recommendation_id: UUID):
    row = db.get(Recommendation, recommendation_id)
    if row is None or (account.role != "manager" and row.author_id != account.id):
        raise NotFound("Recommendation not found")
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.recommendation_id == row.id)
        .order_by(AuditEvent.occurred_at, AuditEvent.id)
    )
    return row, events


def decide(
    db: Session, account: Account, recommendation_id: UUID, status: DecisionStatus, reason: str,
) -> Recommendation:
    row = db.scalar(select(Recommendation).where(Recommendation.id == recommendation_id).with_for_update())
    if row is None:
        raise NotFound("Recommendation not found")
    if row.author_id == account.id:
        raise Forbidden("The author cannot decide their own recommendation")
    if row.status != "pending":
        raise Conflict("Recommendation already decided")
    row.status = status
    db.add(AuditEvent(
        id=uuid4(), recommendation_id=row.id, actor_id=account.id, action=status, reason=reason or None,
    ))
    db.commit()
    return row
