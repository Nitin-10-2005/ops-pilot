"""Origin-indexed M5 features shared by the advanced experiments."""
from dataclasses import dataclass
from datetime import date

import duckdb
import numpy as np
import pandas as pd

from backend.data_integrity import verify_snapshot
from backend.forecast_contract import HORIZON

LOOKBACK = 56
LAGS = (1, 7, 14, 28, 56)
FEATURES = (
    *(f"lag_{lag}" for lag in LAGS), "mean_7", "mean_28", "std_28",
    "zero_fraction_56", "days_since_sale", "last_week_price", "previous_week_price",
    "recent_event_days", "store", "category", "department", "state",
)
DIRECT_FEATURES = (*FEATURES, "days_ahead", "weekday_sin", "weekday_cos", "year_sin", "year_cos")


@dataclass(frozen=True)
class Panel:
    ids: list[str]
    dates: list[date]
    units: np.ndarray
    price: np.ndarray
    event: np.ndarray
    groups: dict[str, np.ndarray]
    hierarchy: np.ndarray


def load_panel(path, checksum: str) -> Panel:
    verify_snapshot(path, checksum)
    with duckdb.connect(config={"threads": 2, "memory_limit": "1GB"}) as db:
        query = """
            SELECT series_id, any_value(store_id), any_value(category_id),
                   any_value(department_id), any_value(state_id), min(date), max(date),
                   count(DISTINCT date), list(units ORDER BY date), list(sell_price ORDER BY date),
                   list((event_name_1 IS NOT NULL OR event_name_2 IS NOT NULL)::INTEGER ORDER BY date)
            FROM read_parquet(?) GROUP BY series_id ORDER BY series_id
        """
        rows = db.execute(query, [str(path)]).fetchall()
    if not rows:
        raise ValueError("No sales series")
    first, last = rows[0][5:7]
    dates = [day.date() for day in pd.date_range(first, last, freq="D")]
    if any(row[5:8] != (first, last, len(dates)) or len(row[8]) != len(dates) for row in rows):
        raise ValueError("Advanced experiments require a complete daily panel")
    groups = {
        name: np.asarray([row[index] for row in rows])
        for index, name in enumerate(("store", "category", "department", "state"), 1)
    }
    hierarchy = np.column_stack([np.unique(group, return_inverse=True)[1] for group in groups.values()])
    units = np.asarray([row[8] for row in rows], dtype=np.float32)
    if not np.isfinite(units).all() or (units < 0).any():
        raise ValueError("Observed sales must be finite and nonnegative")
    return Panel(
        [row[0] for row in rows], dates, units,
        np.asarray([row[9] for row in rows], dtype=np.float32),
        np.asarray([row[10] for row in rows], dtype=np.float32), groups, hierarchy,
    )


def features(panel: Panel, cutoff: int) -> tuple[np.ndarray, np.ndarray]:
    if not LOOKBACK <= cutoff <= len(panel.dates):
        raise ValueError("Origin has insufficient history or is outside the observed calendar")
    demand = panel.units[:, cutoff - LOOKBACK:cutoff]
    # Weekly prices are only taken from complete past weeks. Missing prices use a sentinel.
    price = np.nan_to_num(panel.price[:, [cutoff - 7, cutoff - 14]], nan=-1.0)
    recent = demand[:, -28:]
    since = np.argmax((demand > 0)[:, ::-1], axis=1)
    since = np.where((demand > 0).any(axis=1), since, LOOKBACK)
    tabular = np.column_stack((
        demand[:, [-lag for lag in LAGS]], demand[:, -7:].mean(axis=1),
        recent.mean(axis=1), recent.std(axis=1), (demand == 0).mean(axis=1),
        since, price, panel.event[:, cutoff - 28:cutoff].sum(axis=1), panel.hierarchy,
    )).astype(np.float32)
    return tabular, np.log1p(demand).astype(np.float32)


def direct(tabular: np.ndarray, origin: date) -> np.ndarray:
    days = pd.date_range(origin, periods=HORIZON + 1, freq="D")[1:]
    week = np.asarray(days.day_of_week) * 2 * np.pi / 7
    annual = np.asarray(days.day_of_year) * 2 * np.pi / 365.25
    calendar = np.column_stack((np.arange(1, HORIZON + 1), np.sin(week), np.cos(week), np.sin(annual), np.cos(annual)))
    return np.column_stack((np.repeat(tabular, HORIZON, axis=0), np.tile(calendar, (len(tabular), 1)))).astype(np.float32)


def examples(panel: Panel, cutoff: int, limit: int):
    origins = np.arange(LOOKBACK, cutoff - HORIZON + 1, 7)
    if not len(origins):
        raise ValueError("No training origins before the target window")
    origins = origins[np.linspace(0, len(origins) - 1, min(limit, len(origins)), dtype=int)]
    static, sequences, trees, targets = [], [], [], []
    for end in origins:
        features_at_origin, sequence = features(panel, int(end))
        static.append(features_at_origin)
        sequences.append(sequence)
        trees.append(direct(features_at_origin, panel.dates[end - 1]))
        targets.append(panel.units[:, end:end + HORIZON])
    return tuple(np.concatenate(part) for part in (static, sequences, trees, targets))
