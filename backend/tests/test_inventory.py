import pytest
from pydantic import ValidationError

from backend.inventory import Assumptions, calculate


def test_order_up_to_accounts_for_packs_and_inbound_timing() -> None:
    assumptions = Assumptions(
        on_hand=5, on_order=50, inbound_day=12, backorders=1,
        lead_days=2, review_days=5, pack_size=6,
    )
    result = calculate([3.0] * 28, assumptions)
    assert result["inventory_position"] == 4
    assert result["order_up_to"] == 21
    assert result["quantity"] == 18
    assert result["proposed_balance"][:4] == [1, -2, 13, 10]
    assert result["proposed_stockout_days"] < result["baseline_stockout_days"]


def test_zero_demand_and_zero_error_need_no_order() -> None:
    result = calculate([5.0] * 28, Assumptions(demand_multiplier=0))
    assert result["quantity"] == result["proposed_stockout_days"] == 0


def test_reject_period_outside_forecast() -> None:
    with pytest.raises(ValidationError, match="28-day"):
        Assumptions(lead_days=20, review_days=9)


def test_late_inbound_does_not_suppress_order_that_can_arrive_earlier() -> None:
    opening = Assumptions(
        on_order=100, inbound_day=14, lead_days=3, review_days=11, holding_cost=1, shortage_cost=2,
    )
    result = calculate([5.0] * 28, opening)
    policies = result["policies"]
    assert policies["period_end"]["quantity"] == 0
    assert policies["no_order"]["stockout_days"] == 21
    assert result["quantity"] == 65
    assert result["pre_arrival_stockout_days"] == result["proposed_stockout_days"] == 3
    assert policies["time_phased"]["shortage_cost"] == 60
    assert policies["time_phased"]["total_cost"] == (
        policies["time_phased"]["holding_cost"] + 60
    )
    earlier = opening.model_copy(update={"inbound_day": 4})
    assert calculate([5.0] * 28, earlier)["quantity"] == 0


def test_fractional_demand_zero_balance_is_not_a_stockout() -> None:
    result = calculate([0.05] * 20 + [0.0] * 8, Assumptions(on_hand=1, lead_days=7, review_days=14))
    assert result["baseline_balance"][19:] == [0] * 9
    assert result["baseline_stockout_days"] == result["proposed_stockout_days"] == 0
