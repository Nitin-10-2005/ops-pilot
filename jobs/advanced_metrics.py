import numpy as np

from jobs.forecasting import metrics


def scales_and_weights(history: np.ndarray, prices: np.ndarray):
    seen = np.cumsum(history > 0, axis=1)[:, :-1] > 0
    sq = (np.diff(history.astype(float), axis=1) ** 2 * seen).sum(axis=1)
    counts = seen.sum(axis=1)
    scale = np.divide(sq, counts, out=np.zeros(len(history)), where=counts > 0)
    revenue = (history[:, -28:] * np.nan_to_num(prices[:, -28:], nan=0.0)).sum(axis=1)
    return scale, revenue


def evaluate(actual, predicted, scale, revenue, lower=None, upper=None) -> dict:
    result = metrics(actual, predicted)
    result["bias"] = float((predicted - actual).mean())
    eligible = scale > 0
    rmsse = np.sqrt(np.mean((predicted[eligible] - actual[eligible]) ** 2, axis=1) / scale[eligible])
    weights = revenue[eligible]
    result["rmsse"] = float(rmsse.mean()) if len(rmsse) else None
    result["subset_bottom_level_wrmsse"] = float(np.average(rmsse, weights=weights)) if weights.sum() else None
    result["rmsse_series"] = int(eligible.sum())
    if lower is not None and upper is not None:
        result["coverage_80"] = float(((actual >= lower) & (actual <= upper)).mean())
        result["mean_interval_width"] = float((upper - lower).mean())
        for name, bound, quantile in (("lower", lower, .1), ("upper", upper, .9)):
            error = actual - bound
            result[f"pinball_{name}"] = float(np.maximum(quantile * error, (quantile - 1) * error).mean())
    return result


def conformal_width(residuals: np.ndarray, coverage: float = .8) -> np.ndarray:
    rank = min(len(residuals), int(np.ceil((len(residuals) + 1) * coverage)))
    return np.partition(np.abs(residuals), rank - 1, axis=0)[rank - 1]


def diagnostics(panel, cutoff, actual, predicted) -> dict:
    groups = {
        **panel.groups,
        "intermittency": np.where((panel.units[:, :cutoff] == 0).mean(axis=1) >= .7, "70%+ zero", "under 70% zero"),
    }
    return {
        "by_product": {name: metrics(actual[i], predicted[i]) for i, name in enumerate(panel.ids)},
        "by_horizon": [metrics(actual[:, i], predicted[:, i]) for i in range(actual.shape[1])],
        "by_group": {
            key: {label: metrics(actual[values == label], predicted[values == label]) for label in np.unique(values)}
            for key, values in groups.items()
        },
        "all_zero_series": int((predicted.max(axis=1) == 0).sum()),
        "all_zero_with_positive_actual": int(((predicted.max(axis=1) == 0) & (actual.max(axis=1) > 0)).sum()),
    }
