"""Finite-horizon comparison of replenishment policies on common demand paths."""
from decimal import Decimal
from itertools import product
from math import ceil
from statistics import NormalDist

from backend.inventory import Assumptions, UNIT_TOLERANCE, ZERO

POLICIES = ("no_order", "reorder_point", "period_end", "time_phased")


def allocate_budget(options: list[list[dict]], max_spend: Decimal) -> dict:
    """Enumerate at most 4**7 feasible policy combinations."""
    feasible = (
        (sum(row["simulated_cost"] for row in rows), spend, rows)
        for rows in product(*options)
        if (spend := sum((row["purchase_cost"] for row in rows), ZERO)) <= max_spend
    )
    cost, spend, chosen = min(feasible, key=lambda entry: entry[:2])
    return {"spend": spend, "simulated_cost": cost, "allocation": chosen, "assumption_source": "simulated"}


def compare(forecast: list[float], assumptions: Assumptions, error_sd: float) -> dict:
    predicted = [Decimal(str(units)) * Decimal(str(assumptions.demand_multiplier)) for units in forecast]
    actual = [units * Decimal(str(assumptions.shock_multiplier))
              if assumptions.shock_start <= day <= assumptions.shock_end else units
              for day, units in enumerate(predicted, 1)]
    expected_lead = assumptions.lead_days
    initial_arrival = assumptions.inbound_day + assumptions.supplier_delay
    review = assumptions.review_days
    daily_z = NormalDist().inv_cdf(assumptions.service_level) * error_sd
    pack = assumptions.pack_size

    def simulate(policy, demand):
        initial_balance = Decimal(assumptions.on_hand - assumptions.backorders)
        balance = initial_balance
        arrivals = {initial_arrival: assumptions.on_order} if assumptions.on_order else {}
        orders, balances, cycles = [], [], []
        holding, shortages, unmet, served_demand = ZERO, ZERO, ZERO, ZERO

        for index, realized in enumerate(demand):
            day = index + 1
            balance += arrivals.pop(day, 0)
            can_review = policy == "reorder_point" or index % review == 0
            delivery_day = day + expected_lead + assumptions.supplier_delay
            if policy != "no_order" and can_review and delivery_day <= len(demand):
                horizon = min(expected_lead + review, len(demand) - index)
                buffer = Decimal(str(daily_z * horizon ** .5))
                projected = balance
                shortfall = ZERO
                for step, units in enumerate(predicted[index:index + horizon]):
                    if step:
                        projected += arrivals.get(day + step, 0)
                    projected -= units
                    if step >= expected_lead:
                        shortfall = max(shortfall, -projected)
                target = buffer - projected
                if policy == "time_phased":
                    target = max(target, shortfall)
                if policy == "reorder_point":
                    check_days = min(expected_lead, len(demand) - index)
                    committed = sum((
                        units for when, units in arrivals.items() if when <= day + check_days
                    ), 0)
                    reorder_point = sum(predicted[index:index + check_days], ZERO)
                    reorder_point += Decimal(str(daily_z * check_days ** .5))
                    if balance + committed > reorder_point:
                        target = ZERO
                quantity = max(0, ceil((target - UNIT_TOLERANCE) / pack)) * pack
                if quantity:
                    arrivals[delivery_day] = arrivals.get(delivery_day, 0) + quantity
                    orders.append({"placed_day": day, "arrival_day": delivery_day, "quantity": quantity})
            immediately_filled = min(max(ZERO, balance), realized)
            served_demand += immediately_filled
            unmet += realized - immediately_filled
            balance -= realized
            if abs(balance) <= UNIT_TOLERANCE:
                balance = ZERO
            holding += max(ZERO, balance)
            shortages += max(ZERO, -balance)
            balances.append(float(balance))
            if day % review == 0 or day == len(demand):
                cycles.append(all(value >= 0 for value in balances[index - (index % review):index + 1]))

        holding_cost = holding * Decimal(str(assumptions.holding_cost))
        shortage_cost = shortages * Decimal(str(assumptions.shortage_cost))
        fixed_cost = Decimal(str(assumptions.fixed_order_cost)) * len(orders)
        demand_total = sum(demand, ZERO)
        return {
            "quantity": sum(order["quantity"] for order in orders if order["placed_day"] == 1),
            "ordered_units": sum(order["quantity"] for order in orders), "orders": orders,
            "stockout_days": sum(value < 0 for value in balances), "balances": balances,
            "holding_unit_days": float(holding), "shortage_unit_days": float(shortages),
            "holding_cost": float(holding_cost), "shortage_cost": float(shortage_cost),
            "fixed_order_cost": float(fixed_cost), "total_cost": float(holding_cost + shortage_cost + fixed_cost),
            "cycle_service": sum(cycles) / len(cycles),
            "fill_rate": float(served_demand / demand_total) if demand_total else None,
            "unfilled_on_request": float(unmet), "ending_backorders": max(0.0, -balances[-1]),
        }

    policies = {policy: simulate(policy, actual) for policy in POLICIES}
    sensitivities = []
    for multiplier in (Decimal(".8"), Decimal(1), Decimal("1.2")):
        result = policies["time_phased"] if multiplier == 1 else simulate(
            "time_phased", [units * multiplier for units in actual],
        )
        sensitivities.append({"demand_multiplier": float(multiplier), "stockout_days": result["stockout_days"],
                              "fill_rate": result["fill_rate"], "total_cost": result["total_cost"]})
    recommended = policies["time_phased"]
    baseline = policies["no_order"]
    return {
        "assumption_source": "simulated", "multi_period": True, "quantity": recommended["quantity"],
        "protection_demand": float(sum(predicted[:expected_lead + review], ZERO)),
        "safety_stock": daily_z * (expected_lead + review) ** .5,
        "safety_stock_enabled": error_sd > 0, "daily_error_sd_used": error_sd,
        "order_arrival_day": expected_lead + assumptions.supplier_delay + 1,
        "pre_arrival_stockout_days": sum(
            value < 0 for value in baseline["balances"][:expected_lead + assumptions.supplier_delay]
        ),
        "baseline_stockout_days": baseline["stockout_days"], "proposed_stockout_days": recommended["stockout_days"],
        "baseline_balance": baseline["balances"], "proposed_balance": recommended["balances"],
        "policies": policies, "sensitivity": sensitivities,
        "stockout_path_fraction": sum(item["stockout_days"] > 0 for item in sensitivities) / len(sensitivities),
    }
