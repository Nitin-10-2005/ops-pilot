"""Bounded internal M5 experiments and checksum-verified publication."""
import argparse
import json
import os
import resource
import sys
from dataclasses import asdict
from datetime import timedelta
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import UUID, uuid4

import duckdb
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from backend.data_integrity import sha256, verify_snapshot
from backend.db import data_dir, engine
from backend.forecast_contract import HORIZON
from backend.models import Dataset, ModelRun
from jobs.advanced_features import load_panel
from jobs.advanced_metrics import conformal_width, diagnostics, evaluate, scales_and_weights
from jobs.advanced_models import MODELS, predict, tune
from jobs.files import canonical_json
from jobs.profiles import PROFILES
from jobs.publish import persist_forecasts
from jobs.telemetry import emit


def xgboost_version() -> str:
    try:
        return version("xgboost-cpu")
    except PackageNotFoundError:
        return version("xgboost")


def compare(panel, profile, trials):
    last = len(panel.dates)
    origins = list(range(last - 8 * HORIZON, last, HORIZON))
    leaves, study = tune(panel, origins[:2], profile, trials)
    validation, calibration = [], {model: [] for model in MODELS}
    for index, end in enumerate(origins[2:-1]):
        output, _ = predict(panel, end, profile, leaves)
        truth = panel.units[:, end:end + HORIZON]
        if index < 3:
            scale, revenue = scales_and_weights(panel.units[:, :end], panel.price[:, :end])
            validation.append({
                "train_through": str(panel.dates[end - 1]), "from": str(panel.dates[end]),
                "through": str(panel.dates[end + HORIZON - 1]),
                "metrics": {name: evaluate(truth, forecast, scale, revenue) for name, forecast in output.items()},
            })
        else:
            for name, forecast in output.items():
                calibration[name].append(truth - forecast)
    ranking = {
        model: float(np.mean([window["metrics"][model]["mae"] for window in validation])) for model in MODELS
    }
    winner = min(ranking, key=lambda name: (ranking[name], MODELS.index(name)))
    widths = {name: conformal_width(np.concatenate(residuals)) for name, residuals in calibration.items()}
    cutoff = origins[-1]
    output, _ = predict(panel, cutoff, profile, leaves)
    truth = panel.units[:, cutoff:]
    scale, revenue = scales_and_weights(panel.units[:, :cutoff], panel.price[:, :cutoff])
    holdout = {
        "from": str(panel.dates[cutoff]), "through": str(panel.dates[-1]),
        "status": "reused historical benchmark, previously inspected",
        "metrics": {
            name: evaluate(truth, y, scale, revenue, np.maximum(y - widths[name], 0), y + widths[name])
            for name, y in output.items()
        },
        "diagnostics": {name: diagnostics(panel, cutoff, truth, y) for name, y in output.items()},
    }
    return winner, leaves, widths, {
        "mean_validation_mae": ranking, "validation": validation, "holdout": holdout,
        "optuna_trials": study, "tuning_origins": [str(panel.dates[i - 1]) for i in origins[:2]],
        "calibration_origins": [str(panel.dates[i - 1]) for i in origins[-3:-1]],
    }


def train(dataset_id: str, profile_name: str, trials: int):
    profile = PROFILES[profile_name]
    began = monotonic()
    with Session(engine()) as db:
        dataset = db.get(Dataset, dataset_id)
        if not dataset or dataset.manifest.get("profile") != profile_name:
            raise ValueError("Use the dataset ID for the selected profile")
        dataset_manifest = dataset.manifest
    source = data_dir() / "curated" / f"{dataset_id}.parquet"
    panel = load_panel(source, dataset_manifest["parquet_sha256"])
    winner, leaves, widths, comparison = compare(panel, profile, trials)
    run_id = uuid4()
    origin = panel.dates[-1]
    root = data_dir() / "models"
    root.mkdir(parents=True, exist_ok=True)
    target = root / str(run_id)
    with TemporaryDirectory(dir=root) as scratch:
        stage = Path(scratch) / "bundle"
        stage.mkdir()
        values, importance = predict(panel, len(panel.dates), profile, leaves, stage)
        points = []
        for model, prediction in values.items():
            lower = np.maximum(prediction - widths[model], 0)
            upper = prediction + widths[model]
            for index, series_id in enumerate(panel.ids):
                for step in range(HORIZON):
                    points.append((model, series_id, origin + timedelta(days=step + 1),
                                   float(prediction[index, step]), float(lower[index, step]), float(upper[index, step])))
        frame = pd.DataFrame(points, columns=["model", "series_id", "target_date", "units", "lower", "upper"])
        with duckdb.connect() as db:
            db.register("predictions", frame)
            db.table("predictions").write_parquet(str(stage / "forecast.parquet"), compression="zstd")
        # Compare equal-length intervals in observed history, never claim live drift.
        recent = panel.units[:, -28:]
        previous = panel.units[:, -56:-28]
        peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        manifest = {
            "kind": "advanced-v1", "run_id": str(run_id), "dataset_id": dataset_id, "origin": origin.isoformat(),
            "horizon": HORIZON, "selected_model": winner, "comparison": comparison,
            "dataset_sha256": dataset_manifest["parquet_sha256"], "profile": profile_name,
            "configuration": {**asdict(profile), "lightgbm_leaves": leaves, "seed": 42},
            "interval": {"nominal_coverage": .8, "method": "historical absolute residual quantiles by horizon",
                         "widths": {name: width.tolist() for name, width in widths.items()}},
            "importance": importance,
            "data_quality": {"series": len(panel.ids), "observations": int(panel.units.size),
                             "history_start": str(panel.dates[0]), "history_end": str(origin),
                             "zero_fraction": float((panel.units == 0).mean()),
                             "missing_price_fraction": float(np.isnan(panel.price).mean())},
            "monitoring": {"mode": "historical replay", "previous_28_day_mean": float(previous.mean()),
                           "recent_28_day_mean": float(recent.mean()),
                           "zero_fraction_change": float((recent == 0).mean() - (previous == 0).mean())},
            "resources": {"seconds": monotonic() - began,
                          "parent_peak_rss_bytes": peak_rss if sys.platform == "darwin" else peak_rss * 1024,
                          "snapshot_bytes": source.stat().st_size},
            "versions": {**{name: version(name) for name in ("numpy", "pandas", "duckdb", "lightgbm", "torch", "optuna")},
                         "xgboost": xgboost_version()},
            "source_revision": os.environ.get("OPSPILOT_SOURCE_REVISION"),
            "source_sha256": {p.name: sha256(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
            "artifacts": {p.name: sha256(p) for p in stage.iterdir()},
        }
        (stage / "manifest.json").write_text(canonical_json(manifest) + "\n", encoding="utf-8")
        stage.rename(target)
    with Session(engine()) as db, db.begin():
        db.add(ModelRun(id=run_id, dataset_id=dataset_id, origin=origin, selected_model=winner, manifest=manifest))
    emit("forecast_train", run_id=str(run_id), profile=profile_name, model=winner, **manifest["resources"])
    return run_id, manifest


def publish(run_id: UUID) -> int:
    root = data_dir() / "models" / str(run_id)
    with Session(engine()) as db:
        run = db.get(ModelRun, run_id)
        if run is None or run.manifest.get("kind") != "advanced-v1":
            raise ValueError("Advanced run not found")
        if json.loads((root / "manifest.json").read_text()) != run.manifest:
            raise ValueError("Advanced manifest does not match the registry")
        expected = {"lightgbm.txt", "xgboost.ubj", "gru.pt", "forecast.parquet"}
        if set(run.manifest["artifacts"]) != expected:
            raise ValueError("Unexpected advanced bundle")
        for name, checksum in run.manifest["artifacts"].items():
            verify_snapshot(root / name, checksum)
        dataset = db.get(Dataset, run.dataset_id)
        if (dataset is None or run.origin != dataset.last_date or run.manifest["horizon"] != HORIZON
                or run.manifest["dataset_sha256"] != dataset.manifest["parquet_sha256"]):
            raise ValueError("Advanced bundle references a different snapshot, origin or horizon")
        verify_snapshot(data_dir() / "curated" / f"{run.dataset_id}.parquet", run.manifest["dataset_sha256"])
        with duckdb.connect() as db_reader:
            frame = db_reader.execute("SELECT * FROM read_parquet(?)", [str(root / "forecast.parquet")]).df()
        frame["target_date"] = frame["target_date"].dt.date
        daily = frame.groupby(["model", "series_id"])["target_date"].agg(["min", "max", "nunique", "size"])
        if (
            set(frame.model) != set(MODELS) or len(daily) != dataset.series_count * len(MODELS)
            or frame.series_id.nunique() != dataset.series_count
            or not (daily["min"] == run.origin + timedelta(days=1)).all()
            or not (daily["max"] == run.origin + timedelta(days=HORIZON)).all()
            or not (daily["nunique"] == HORIZON).all() or not (daily["size"] == HORIZON).all()
        ):
            raise ValueError("Bundle does not cover contiguous forecast dates for every model and series")
        rows = frame.assign(run_id=run_id, dataset_id=run.dataset_id).to_dict("records")
    return persist_forecasts(run_id, rows)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    fit = commands.add_parser("train")
    fit.add_argument("dataset_id")
    fit.add_argument("--profile", choices=PROFILES, required=True)
    fit.add_argument("--trials", type=int, choices=range(1, 7), default=3)
    batch = commands.add_parser("publish")
    batch.add_argument("run_id", type=UUID)
    args = parser.parse_args()
    if args.action == "publish":
        print(args.run_id, publish(args.run_id), "forecast points")
    else:
        run_id, manifest = train(args.dataset_id, args.profile, args.trials)
        print(run_id, manifest["selected_model"], canonical_json(manifest["resources"]))


if __name__ == "__main__":
    main()
