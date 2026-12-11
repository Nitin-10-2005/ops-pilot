from datetime import date, timedelta

import numpy as np
import pytest

from backend.inventory import Assumptions
from backend.multi_period import compare
from jobs.advanced_features import Panel, direct, examples, features
from jobs.advanced_metrics import conformal_width, evaluate, scales_and_weights


def test_features_and_labels_are_as_of_the_origin():
    days = [date(2020, 1, 1) + timedelta(days=i) for i in range(150)]
    values = np.arange(150, dtype=np.float32)[None, :]
    price = np.ones_like(values)
    events = np.zeros_like(values)
    panel = Panel(["a"], days, values, price, events, {}, np.zeros((1, 4)))
    static, sequence, x, y = examples(panel, 110, 4)
    assert y.max() <= 109
    assert len(x) == 28 * len(y)
    before, _ = features(panel, 110)
    values[0, 110:] = 10000
    price[0, 110:] = 900
    events[0, 110:] = 1
    after, _ = features(panel, 110)
    np.testing.assert_array_equal(before, after)
    np.testing.assert_array_equal(x, examples(panel, 110, 4)[2])
    assert direct(static[:1], days[109]).shape[0] == 28
    assert sequence.shape[1] == 56


def test_interval_scoring_and_subset_wrmsse_ignore_undefined_scales():
    history = np.array([[0, 2, 4, 6], [0, 0, 0, 0]], dtype=float)
    scale, revenue = scales_and_weights(history, np.ones_like(history))
    result = evaluate(np.array([[1, 2], [0, 0]]), np.array([[2, 3], [0, 0]]),
                      scale, revenue, np.zeros((2, 2)), np.ones((2, 2)))
    assert result["rmsse_series"] == 1
    assert result["subset_bottom_level_wrmsse"] == pytest.approx(.5)
    assert result["coverage_80"] == .75
    np.testing.assert_array_equal(conformal_width(np.array([[1, 3], [-4, 2], [0, -7]])), [4, 7])


def test_repeated_inventory_compares_identical_shock_and_supplier_delay():
    assumptions = Assumptions(
        multi_period=True, lead_days=2, review_days=4, holding_cost=1,
        shortage_cost=2, fixed_order_cost=3, supplier_delay=1,
        shock_start=10, shock_end=12, shock_multiplier=2,
    )
    outcome = compare([3.0] * 28, assumptions, 0)
    baseline = outcome["policies"]["no_order"]
    timed = outcome["policies"]["time_phased"]
    assert baseline["ending_backorders"] == 93
    assert baseline["fill_rate"] == baseline["cycle_service"] == 0
    assert 0 < timed["fill_rate"] <= 1
    assert len(timed["orders"]) > 1
    assert timed["orders"][0]["arrival_day"] == 4
    assert timed["fixed_order_cost"] == len(timed["orders"]) * 3
    assert timed["total_cost"] == timed["fixed_order_cost"] + timed["holding_cost"] + timed["shortage_cost"]
    assert len(outcome["sensitivity"]) == 3
