from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from backend.data_integrity import verify_snapshot
from backend.forecast_contract import HORIZON

SEASON = 7
HISTORY = 28
TRAIN_STRIDE = 7
VALIDATION_FOLDS = 4
MIN_TRAIN_DAYS = 2 * (HISTORY + HORIZON)


@dataclass(frozen=True)
class History:
    series: tuple[str, ...]
    dates: tuple[date, ...]
    units: np.ndarray


def read_history(path: Path, checksum: str) -> History:
    verify_snapshot(path, checksum)
    with duckdb.connect(config={"threads": 2}) as connection:
        frame = connection.execute(
            "SELECT series_id, date, units FROM read_parquet(?)", [str(path)]
        ).df()
    matrix = frame.pivot(index="series_id", columns="date", values="units").sort_index(axis=1)
    values = matrix.to_numpy(dtype=np.float32)
    if not values.size or not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("History must be a complete grid of nonnegative daily observations")
    dates = tuple(day.date() for day in matrix.columns)
    if (dates[-1] - dates[0]).days + 1 != len(dates):
        raise ValueError("History dates must be consecutive")
    return History(tuple(matrix.index), dates, values)


@dataclass(frozen=True)
class Fold:
    train_end: int
    target_end: int


def chronological_folds(days: int) -> tuple[Fold, ...]:
    first = days - (VALIDATION_FOLDS + 1) * HORIZON
    if first < MIN_TRAIN_DAYS:
        raise ValueError(f"Need at least {MIN_TRAIN_DAYS + (VALIDATION_FOLDS + 1) * HORIZON} days")
    return tuple(Fold(end, end + HORIZON) for end in range(first, days, HORIZON))


def history_features(values: np.ndarray) -> np.ndarray:
    log_values = np.log1p(values)
    return np.concatenate(
        (
            log_values,
            log_values[:, -SEASON:].mean(axis=1, keepdims=True),
            log_values.mean(axis=1, keepdims=True),
            (values == 0).mean(axis=1, keepdims=True),
        ),
        axis=1,
    ).astype(np.float32)


def examples(history: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    # Each example uses one origin for all 28 targets. Pass only the training slice.
    windows = sliding_window_view(history, HISTORY + HORIZON, axis=1)
    offset = (windows.shape[1] - 1) % TRAIN_STRIDE
    windows = windows[:, offset::TRAIN_STRIDE]
    windows = windows.reshape(-1, HISTORY + HORIZON)
    return history_features(windows[:, :HISTORY]), windows[:, HISTORY:].copy()


def horizon_features(features: np.ndarray) -> np.ndarray:
    rows = np.repeat(features, HORIZON, axis=0)
    offsets = np.tile(np.arange(1, HORIZON + 1, dtype=np.float32), len(features))
    return np.column_stack((rows, offsets))


def metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    errors = actual.astype(np.float64) - predicted
    absolute_error = np.abs(errors).sum()
    units = actual.sum(dtype=np.float64)
    return {
        "mae": float(absolute_error / errors.size),
        "rmse": float(np.sqrt(np.square(errors).mean())),
        "wape": float(absolute_error / units) if units else None,
        "observations": errors.size,
    }
