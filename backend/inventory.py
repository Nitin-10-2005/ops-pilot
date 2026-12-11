from decimal import Decimal
from math import ceil
from statistics import NormalDist

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.forecast_contract import HORIZON

ZERO = Decimal(0)
UNIT_TOLERANCE = Decimal("0.000000001")


class Assumptions(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    on_hand: int = Field(default=0, ge=0, le=1_000_000)
    on_order: int = Field(default=0, ge=0, le=1_000_000)
    inbound_day: int = Field(default=1, ge=1, le=HORIZON)
    backorders: int = Field(default=0, ge=0, le=1_000_000)
    lead_days: int = Field(default=7, ge=1, le=27)
    review_days: int = Field(default=7, ge=1, le=27)
    service_level: float = Field(default=0.95, ge=0.5, le=0.999)
    daily_error_sd: float = Field(default=0, ge=0, le=10_000)
    pack_size: int = Field(default=1, ge=1, le=10_000)
    demand_multiplier: float = Field(default=1, ge=0, le=5)
    holding_cost: float = Field(default=0, ge=0, le=100_000)
    shortage_cost: float = Field(default=0, ge=0, le=100_000)
    multi_period: bool = False
    fixed_order_cost: float = Field(default=0, ge=0, le=100_000)
    shock_multiplier: float = Field(default=1, ge=0, le=5)
    shock_start: int = Field(default=1, ge=1, le=HORIZON)
    shock_end: int = Field(default=HORIZON, ge=1, le=HORIZON)
    supplier_delay: int = Field(default=0, ge=0, le=HORIZON)
    use_forecast_error: bool = False

    @model_validator(mode="after")
    def check_period(self):
        if self.lead_days + self.review_days > HORIZON:
            raise ValueError(f"Lead time plus review period must fit the {HORIZON}-day forecast")
        if self.shock_start > self.shock_end:
            raise ValueError("Shock end must be on or after shock start")
        return self


def calculate(forecast: list[float], assumptions: Assumptions) -> dict:
    days = assumptions.lead_days + assumptions.review_days
    arrival = assumptions.lead_days + 1
    demand = [Decimal(str(units)) * Decimal(str(assumptions.demand_multiplier)) for units in forecast]
    protection_demand = sum(demand[:days], ZERO)
    safety_stock = Decimal(str(
        NormalDist().inv_cdf(assumptions.service_level) * assumptions.daily_error_sd * days**0.5
    ))
    order_up_to = ceil(protection_demand + safety_stock - UNIT_TOLERANCE)
    position = assumptions.on_hand + (
        assumptions.on_order if assumptions.inbound_day <= days else 0
    ) - assumptions.backorders
    def project(proposed_units: int) -> list[Decimal]:
        balance = Decimal(assumptions.on_hand - assumptions.backorders)
        balances = []
        for day, units in enumerate(demand, start=1):
            if day == assumptions.inbound_day:
                balance += assumptions.on_order
            if day == arrival:
                balance += proposed_units
            balance -= units
            balances.append(ZERO if abs(balance) <= UNIT_TOLERANCE else balance)
        return balances

    baseline = project(0)
    end_target = safety_stock - baseline[days - 1]
    prefix_target = -min(baseline[arrival - 1:days])

    def rounded_order(target: Decimal) -> int:
        packs = max(0, ceil((target - UNIT_TOLERANCE) / assumptions.pack_size))
        return packs * assumptions.pack_size

    def score(quantity: int, balances: list[Decimal]) -> dict:
        holding = sum((max(ZERO, balance) for balance in balances), ZERO)
        shortage = sum((max(ZERO, -balance) for balance in balances), ZERO)
        holding_cost = holding * Decimal(str(assumptions.holding_cost))
        shortage_cost = shortage * Decimal(str(assumptions.shortage_cost))
        return {
            "quantity": quantity,
            "stockout_days": sum(balance < 0 for balance in balances),
            "holding_unit_days": float(holding),
            "shortage_unit_days": float(shortage),
            "holding_cost": float(holding_cost),
            "shortage_cost": float(shortage_cost),
            "total_cost": float(holding_cost + shortage_cost),
            "balances": [float(balance) for balance in balances],
        }

    quantity = rounded_order(max(prefix_target, end_target))
    period_order = rounded_order(end_target)
    policies = {
        "no_order": score(0, baseline),
        "period_end": score(period_order, project(period_order)),
        "time_phased": score(quantity, project(quantity)),
    }
    proposed = policies["time_phased"]
    return {
        "assumption_source": "simulated",
        "quantity": quantity,
        "order_up_to": order_up_to,
        "inventory_position": position,
        "protection_demand": float(protection_demand),
        "safety_stock": float(safety_stock),
        "safety_stock_enabled": assumptions.daily_error_sd > 0,
        "order_arrival_day": arrival,
        "pre_arrival_stockout_days": sum(balance < 0 for balance in baseline[:arrival - 1]),
        "baseline_stockout_days": policies["no_order"]["stockout_days"],
        "proposed_stockout_days": proposed["stockout_days"],
        "baseline_balance": policies["no_order"]["balances"],
        "proposed_balance": proposed["balances"],
        "policies": policies,
    }
