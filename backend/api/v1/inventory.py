from typing import Annotated
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import recommendations as service
from backend.domain_errors import InvalidScenario
from backend.forecast_data import Model
from backend.inventory import Assumptions
from backend.models import Account, ModelRun, Recommendation, SavedScenario
from backend.multi_period import allocate_budget
from backend.security import Actor, Db, require_origin, roles

router = APIRouter(prefix="/inventory", tags=["inventory"])
Analyst = Annotated[Account, Depends(roles("analyst"))]
Manager = Annotated[Account, Depends(roles("manager"))]


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: UUID
    series_id: str = Field(min_length=1, max_length=120)
    model: Model | None = None
    assumptions: Assumptions


class Submission(Scenario):
    request_id: UUID


class BudgetLine(Scenario):
    purchasing_unit_cost: Decimal = Field(gt=0, le=100_000, decimal_places=2)


class Budget(BaseModel):
    max_spend: Decimal = Field(ge=0, le=10_000_000, decimal_places=2)
    lines: list[BudgetLine] = Field(min_length=1, max_length=7)


@router.post("/budget", dependencies=[Depends(require_origin)])
def allocate(request: Budget, db: Db, account: Actor):
    if len({(line.run_id, line.series_id) for line in request.lines}) != len(request.lines):
        raise InvalidScenario("Each product and forecast run may appear only once")
    results = []
    for line in request.lines:
        assumptions = line.assumptions.model_copy(update={"multi_period": True})
        _, _, outcome = service.simulate(db, line.run_id, line.series_id, line.model, assumptions)
        results.append((line, outcome["policies"]))
    options = [[
        {"series_id": line.series_id, "policy": name, "ordered_units": policy["ordered_units"],
         "purchase_cost": line.purchasing_unit_cost * policy["ordered_units"],
         "simulated_cost": policy["total_cost"], "stockout_days": policy["stockout_days"],
         "fill_rate": policy["fill_rate"], "baseline_stockout_days": policies["no_order"]["stockout_days"]}
        for name, policy in policies.items()
    ] for line, policies in results]
    return allocate_budget(options, request.max_spend)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: service.DecisionStatus
    reason: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def reject_with_reason(self):
        if self.status == "rejected" and not self.reason:
            raise ValueError("A rejection requires a reason")
        return self


def summary(row: Recommendation):
    return {
        "id": row.id, "author_id": row.author_id, "run_id": row.run_id, "series_id": row.series_id,
        "model": row.model, "status": row.status, "quantity": row.quantity, "created_at": row.created_at,
    }


@router.post("/simulate", dependencies=[Depends(require_origin)])
def scenario_result(scenario: Scenario, db: Db, account: Actor):
    _, model, outcome = service.simulate(
        db, scenario.run_id, scenario.series_id, scenario.model, scenario.assumptions,
    )
    return {"model": model, **outcome}


@router.post("/recommendations", status_code=201, dependencies=[Depends(require_origin)])
def submit(scenario: Submission, db: Db, account: Analyst):
    row = service.submit(
        db, account, scenario.request_id, scenario.run_id, scenario.series_id,
        scenario.model, scenario.assumptions,
    )
    return summary(row)


@router.get("/recommendations")
def recommendations(
    db: Db, account: Actor, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100),
    pending: bool = False, search: str = Query("", max_length=120), oldest_first: bool = False,
):
    return [summary(row) for row in service.visible_recommendations(
        db, account, offset, limit, pending, search, oldest_first,
    )]


@router.get("/recommendations/{recommendation_id}")
def recommendation(recommendation_id: UUID, db: Db, account: Actor):
    row, events = service.recommendation_history(db, account, recommendation_id)
    return {
        **summary(row),
        "forecast_origin": db.get(ModelRun, row.run_id).origin,
        "assumptions": row.assumptions,
        "outcome": row.outcome,
        "audit": [
            {
                "action": event.action, "actor_id": event.actor_id, "reason": event.reason,
                "occurred_at": event.occurred_at,
            }
            for event in events
        ],
    }


@router.post("/recommendations/{recommendation_id}/decision", dependencies=[Depends(require_origin)])
def decide(recommendation_id: UUID, decision: Decision, db: Db, account: Manager):
    return summary(service.decide(db, account, recommendation_id, decision.status, decision.reason))


def scenario_snapshot(row: SavedScenario):
    return {
        "id": row.id, "run_id": row.run_id, "series_id": row.series_id, "model": row.model,
        "created_at": row.created_at, "assumptions": row.assumptions, "outcome": row.outcome,
    }


@router.post("/scenarios", status_code=201, dependencies=[Depends(require_origin)])
def save(scenario: Submission, db: Db, account: Actor):
    return scenario_snapshot(service.save_scenario(
        db, account, scenario.request_id, scenario.run_id, scenario.series_id,
        scenario.model, scenario.assumptions,
    ))


@router.get("/scenarios")
def scenarios(db: Db, account: Actor, offset: int = Query(0, ge=0)):
    return [scenario_snapshot(row) for row in service.saved_scenarios(db, account, offset)]
