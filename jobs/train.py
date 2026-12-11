import argparse
import os
import platform
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from backend.db import data_dir, engine
from backend.models import Dataset, ModelRun
from jobs.estimators import (
    ARTIFACTS,
    BOOSTING_ROUNDS,
    LIGHTGBM_PARAMS,
    MODELS,
    fit_models,
)
from backend.data_integrity import sha256
from jobs.files import canonical_json
from jobs.forecasting import (
    HISTORY,
    HORIZON,
    SEASON,
    TRAIN_STRIDE,
    History,
    chronological_folds,
    metrics,
    read_history,
)
from jobs.torch_model import BATCH_SIZE, EPOCHS, HIDDEN, LEARNING_RATE, SEED

FORMAT_VERSION = 1


def evaluate(history: History) -> tuple[str, dict]:
    folds = chronological_folds(len(history.dates))
    results = []
    for fold in folds[:-1]:
        training = history.units[:, :fold.train_end]
        actual = history.units[:, fold.train_end:fold.target_end]
        predictions = fit_models(training).predict(training)
        results.append(
            {
                "train_through": str(history.dates[fold.train_end - 1]),
                "from": str(history.dates[fold.train_end]),
                "through": str(history.dates[fold.target_end - 1]),
                "metrics": {name: metrics(actual, prediction) for name, prediction in predictions.items()},
            }
        )
    average = {
        name: sum(result["metrics"][name]["mae"] for result in results) / len(results)
        for name in MODELS
    }
    selected = min(MODELS, key=average.__getitem__)
    holdout = folds[-1]
    training = history.units[:, :holdout.train_end]
    actual = history.units[:, holdout.train_end:holdout.target_end]
    predictions = fit_models(training).predict(training)
    return selected, {
        "validation": results,
        "mean_validation_mae": average,
        "holdout": {
            "train_through": str(history.dates[holdout.train_end - 1]),
            "from": str(history.dates[holdout.train_end]),
            "through": str(history.dates[holdout.target_end - 1]),
            "metrics": {name: metrics(actual, prediction) for name, prediction in predictions.items()},
            "diagnostics": {
                name: {
                    "by_product": {
                        series: metrics(actual[index], prediction[index])
                        for index, series in enumerate(history.series)
                    },
                    "by_horizon": [
                        metrics(actual[:, index], prediction[:, index]) for index in range(HORIZON)
                    ],
                }
                for name, prediction in predictions.items()
            },
        },
    }


def train(dataset_id: str) -> tuple[UUID, dict]:
    with Session(engine()) as session:
        dataset = session.get(Dataset, dataset_id)
        if dataset is None:
            raise ValueError("Unknown dataset ID")
        history = read_history(
            data_dir() / "curated" / f"{dataset_id}.parquet", dataset.manifest["parquet_sha256"]
        )

    selected, comparison = evaluate(history)
    bundle = fit_models(history.units)
    run_id = uuid4()
    model_root = data_dir() / "models"
    model_root.mkdir(parents=True, exist_ok=True)
    directory = model_root / str(run_id)
    with TemporaryDirectory(dir=model_root) as staging:
        staged = Path(staging) / "bundle"
        staged.mkdir()
        bundle.save(staged)
        manifest = {
            "format_version": FORMAT_VERSION,
            "run_id": str(run_id),
            "dataset_id": dataset_id,
            "dataset_sha256": dataset.manifest["parquet_sha256"],
            "origin": str(history.dates[-1]),
            "horizon": HORIZON,
            "selected_model": selected,
            "selection_metric": "mean validation MAE",
            "comparison": comparison,
            "artifacts": {name: sha256(staged / name) for name in ARTIFACTS.values()},
            "versions": {
                name: version(name) for name in ("numpy", "pandas", "duckdb", "scipy", "lightgbm", "torch")
            },
            "runtime": {
                "python": platform.python_version(), "platform": platform.platform(),
                "image_id": os.environ.get("OPSPILOT_IMAGE_ID"),
                "constraints_sha256": sha256(Path(__file__).resolve().parents[1] / "constraints.txt"),
                "job_source_sha256": {
                    source.name: sha256(source) for source in sorted(Path(__file__).parent.glob("*.py"))
                },
            },
            "configuration": {
                "history_days": HISTORY,
                "training_origin_stride": TRAIN_STRIDE,
                "seasonal_period": SEASON,
                "lightgbm": {**LIGHTGBM_PARAMS, "rounds": BOOSTING_ROUNDS},
                "pytorch": {
                    "seed": SEED, "hidden": HIDDEN, "epochs": EPOCHS,
                    "batch_size": BATCH_SIZE, "learning_rate": LEARNING_RATE,
                },
            },
        }
        (staged / "manifest.json").write_text(canonical_json(manifest) + "\n", encoding="utf-8")
        staged.rename(directory)

    # Only registered bundles are eligible for publication. A database failure can leave
    # an unreferenced directory, but cannot expose a missing or partially written bundle.
    with Session(engine()) as session, session.begin():
        session.add(ModelRun(
            id=run_id, dataset_id=dataset_id, origin=history.dates[-1],
            selected_model=selected, manifest=manifest,
        ))
    return run_id, manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate and train a versioned M5 model bundle.")
    parser.add_argument("dataset_id")
    args = parser.parse_args()
    run_id, manifest = train(args.dataset_id)
    print(run_id, manifest["selected_model"])
    print(canonical_json(manifest["comparison"]))


if __name__ == "__main__":
    main()
