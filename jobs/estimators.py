from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import lightgbm as lgb
import numpy as np

from jobs.forecasting import (
    HISTORY,
    HORIZON,
    SEASON,
    examples,
    history_features,
    horizon_features,
)
from jobs.torch_model import SEED

MODELS = ("seasonal_naive", "lightgbm", "pytorch")
ARTIFACTS = {"lightgbm": "lightgbm.txt", "pytorch": "pytorch.pt"}
LIGHTGBM_PARAMS = {
    "objective": "regression_l1",
    "learning_rate": 0.08,
    "num_leaves": 24,
    "min_data_in_leaf": 64,
    "verbosity": -1,
    "num_threads": 2,
    "seed": SEED,
    "deterministic": True,
    "force_col_wise": True,
}
BOOSTING_ROUNDS = 100

def fit_network(features: np.ndarray, targets: np.ndarray) -> bytes:
    # The macOS LightGBM and PyTorch wheels load different OpenMP runtimes.
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        tensors, weights = directory / "training.npz", directory / "network.pt"
        np.savez(tensors, features=features, targets=targets)
        subprocess.run(
            [sys.executable, "-m", "jobs.torch_model", "fit", tensors, weights], check=True
        )
        return weights.read_bytes()


def predict_network(weights: bytes, features: np.ndarray) -> np.ndarray:
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        tensors = directory / "features.npy"
        checkpoint = directory / "network.pt"
        predictions = directory / "predictions.npy"
        np.save(tensors, features)
        checkpoint.write_bytes(weights)
        subprocess.run(
            [sys.executable, "-m", "jobs.torch_model", "predict", tensors, checkpoint, predictions],
            check=True,
        )
        return np.load(predictions, allow_pickle=False)


@dataclass
class ModelBundle:
    booster: lgb.Booster
    neural_weights: bytes

    def predict(self, history: np.ndarray) -> dict[str, np.ndarray]:
        recent = history[:, -HISTORY:]
        features = history_features(recent)
        neural = predict_network(self.neural_weights, features)
        predictions = {
            "seasonal_naive": np.tile(recent[:, -SEASON:], (1, HORIZON // SEASON)),
            "lightgbm": self.booster.predict(
                horizon_features(features), num_threads=2
            ).reshape(len(history), HORIZON),
            "pytorch": np.expm1(neural),
        }
        if not all(np.isfinite(values).all() for values in predictions.values()):
            raise ValueError("Model produced nonfinite predictions")
        return {name: np.maximum(values, 0) for name, values in predictions.items()}

    def save(self, directory: Path) -> None:
        self.booster.save_model(str(directory / ARTIFACTS["lightgbm"]))
        (directory / ARTIFACTS["pytorch"]).write_bytes(self.neural_weights)

    @classmethod
    def load(cls, directory: Path) -> "ModelBundle":
        booster = lgb.Booster(model_file=str(directory / ARTIFACTS["lightgbm"]))
        return cls(booster, (directory / ARTIFACTS["pytorch"]).read_bytes())


def fit_models(history: np.ndarray) -> ModelBundle:
    features, targets = examples(history)
    training = lgb.Dataset(horizon_features(features), label=targets.ravel())
    booster = lgb.train(LIGHTGBM_PARAMS, training, num_boost_round=BOOSTING_ROUNDS)
    return ModelBundle(booster, fit_network(features, targets))
