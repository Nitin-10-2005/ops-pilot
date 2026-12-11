import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import lightgbm as lgb
import numpy as np
import optuna
import xgboost as xgb

from backend.forecast_contract import HORIZON
from jobs.advanced_features import DIRECT_FEATURES, direct, examples, features

MODELS = ("seasonal_naive", "tsb", "lightgbm", "xgboost", "gru")


def tsb(history, alpha=.15, beta=.15):
    size = np.zeros(len(history), dtype=np.float32)
    probability = np.zeros_like(size)
    seen = np.zeros(len(history), dtype=bool)
    for day in history.T:
        occurred = day > 0
        probability += beta * (occurred - probability)
        size = np.where(occurred, np.where(seen, size + alpha * (day - size), day), size)
        seen |= occurred
    return np.repeat((size * probability)[:, None], HORIZON, axis=1)


def train_lightgbm(x, y, profile, leaves):
    return lgb.train(
        {"objective": "poisson", "learning_rate": .08, "num_leaves": leaves,
         "min_data_in_leaf": 50, "verbosity": -1, "num_threads": 2,
         "seed": 42, "deterministic": True, "force_col_wise": True},
        lgb.Dataset(x, label=y.ravel(), feature_name=list(DIRECT_FEATURES)),
        num_boost_round=profile.boosting_rounds,
    )


def tune(panel, origins, profile, trials):
    def objective(trial):
        leaves = trial.suggest_categorical("num_leaves", [12, 18, 24, 30, 36, 42])
        errors = []
        for end in origins:
            _, _, x, y = examples(panel, end, profile.train_origins)
            tree = train_lightgbm(x, y, profile, leaves)
            at_origin, _ = features(panel, end)
            predicted = tree.predict(direct(at_origin, panel.dates[end - 1]), num_threads=2)
            errors.append(np.abs(predicted - panel.units[:, end:end + HORIZON].ravel()).mean())
        return float(np.mean(errors))

    study = optuna.create_study(sampler=optuna.samplers.GridSampler(
        {"num_leaves": [12, 18, 24, 30, 36, 42]}, seed=42,
    ))
    study.optimize(objective, n_trials=trials, timeout=240)
    return study.best_params["num_leaves"], [
        {"parameters": trial.params, "validation_mae": trial.value} for trial in study.trials
    ]


def predict(panel, cutoff, profile, leaves, destination: Path | None = None):
    static, sequence, x, y = examples(panel, cutoff, profile.train_origins)
    origin_features, test_sequence = features(panel, cutoff)
    test = direct(origin_features, panel.dates[cutoff - 1])
    gbm = train_lightgbm(x, y, profile, leaves)
    other = xgb.train(
        {"objective": "count:poisson", "learning_rate": .08, "max_depth": 5,
         "tree_method": "hist", "nthread": 2, "seed": 42},
        xgb.DMatrix(x, label=y.ravel(), feature_names=list(DIRECT_FEATURES), nthread=2),
        num_boost_round=profile.boosting_rounds,
    )
    with TemporaryDirectory() as directory:
        scratch = Path(directory)
        inputs = scratch / "arrays.npz"
        np.savez(
            inputs, static=static, sequence=sequence, targets=y,
            test_static=origin_features, test_sequence=test_sequence,
        )
        subprocess.run(
            [sys.executable, "-m", "jobs.gru", str(inputs), str(scratch), "--epochs", str(profile.gru_epochs)],
            check=True, timeout=360,
        )
        neural = np.load(scratch / "gru-predictions.npy", allow_pickle=False)
        if destination:
            (destination / "gru.pt").write_bytes((scratch / "gru.pt").read_bytes())
    predictions = {
        "seasonal_naive": np.tile(panel.units[:, cutoff - 7:cutoff], (1, HORIZON // 7)),
        "tsb": tsb(panel.units[:, :cutoff]),
        "lightgbm": gbm.predict(test, num_threads=2).reshape(-1, HORIZON),
        "xgboost": other.predict(
            xgb.DMatrix(test, feature_names=list(DIRECT_FEATURES), nthread=2)
        ).reshape(-1, HORIZON),
        "gru": neural,
    }
    if not all(np.isfinite(value).all() and (value >= 0).all() for value in predictions.values()):
        raise ValueError("An advanced model produced invalid point forecasts")
    if destination:
        gbm.save_model(str(destination / "lightgbm.txt"))
        other.save_model(destination / "xgboost.ubj")
    importance = {"lightgbm": dict(zip(DIRECT_FEATURES, gbm.feature_importance(importance_type="gain").tolist())),
                  "xgboost": other.get_score(importance_type="gain")}
    return predictions, importance
