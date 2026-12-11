"""Local-only MLflow mirror with PostgreSQL as the operational activation ledger."""
import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import mlflow
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.data_integrity import verify_snapshot
from backend.db import data_dir, engine
from backend.models import Dataset, ModelActivation, ModelRun
from jobs.advanced import publish
from jobs.telemetry import emit


def local_client():
    root = data_dir() / "mlflow"
    root.mkdir(parents=True, exist_ok=True)
    uri = f"sqlite:///{root / 'tracking.db'}"
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    return root, MlflowClient(tracking_uri=uri, registry_uri=uri)


def model_name(dataset_id):
    return f"opspilot-{dataset_id}"


def verify_registry_bundle(client, registration, manifest):
    if client.get_run(registration.run_id).info.status != "FINISHED":
        raise ValueError("MLflow model run is not complete")
    with TemporaryDirectory() as destination:
        bundle = Path(client.download_artifacts(registration.run_id, "bundle", destination))
        if json.loads((bundle / "manifest.json").read_text(encoding="utf-8")) != manifest:
            raise ValueError("MLflow bundle manifest mismatch")
        for name, digest in manifest["artifacts"].items():
            verify_snapshot(bundle / name, digest)


def register(run_id: UUID):
    publish(run_id)
    with Session(engine()) as db, db.begin():
        run = db.get(ModelRun, run_id)
        if run is None or run.manifest.get("kind") != "advanced-v1":
            raise ValueError("Only advanced experiment runs can be tracked")
        db.execute(select(func.pg_advisory_xact_lock(2202203)))
        dataset = db.get(Dataset, run.dataset_id)
        independent = dataset.manifest.get("provenance") == "independent"
        return _register(run_id, run.manifest, independent)


def _register(run_id, manifest, independent):
    root, client = local_client()
    name = model_name(manifest["dataset_id"])
    try:
        client.get_registered_model(name)
    except MlflowException as error:
        if error.error_code != "RESOURCE_DOES_NOT_EXIST":
            raise
        client.create_registered_model(name)
    for existing in client.search_model_versions(f"name = '{name}'"):
        if existing.tags.get("opspilot_run") == str(run_id):
            verify_registry_bundle(client, existing, manifest)
            return existing
    experiment_name = "OpsPilot independent experiments" if independent else "OpsPilot restricted M5"
    access = "independent" if independent else "restricted"
    experiment = client.get_experiment_by_name(experiment_name)
    if experiment is None:
        experiment_id = client.create_experiment(experiment_name, artifact_location=(root / "artifacts").as_uri())
    else:
        experiment_id = experiment.experiment_id
    bundle = data_dir() / "models" / str(run_id)
    tracked = client.create_run(experiment_id, tags={
        "opspilot_run": str(run_id), "dataset": manifest["dataset_id"], "data_access": access,
        "evaluation": manifest["comparison"]["holdout"]["status"],
    })
    tracking_id = tracked.info.run_id
    try:
        for key, value in manifest["configuration"].items():
            client.log_param(tracking_id, key, value)
        for model, score in manifest["comparison"]["mean_validation_mae"].items():
            client.log_metric(tracking_id, f"{model}.selection.mae", score)
        for model, scores in manifest["comparison"]["holdout"]["metrics"].items():
            for metric, value in scores.items():
                if value is not None:
                    client.log_metric(tracking_id, f"{model}.historical_holdout.{metric}", value)
        client.log_artifacts(tracking_id, str(bundle), "bundle")
        client.set_terminated(tracking_id)
        registration = client.create_model_version(
            name, f"{tracked.info.artifact_uri}/bundle", tracking_id,
            tags={"opspilot_run": str(run_id), "profile": manifest["profile"], "data_access": access},
        )
    except Exception:
        client.set_terminated(tracking_id, "FAILED")
        raise
    verify_registry_bundle(client, registration, manifest)
    emit("model_registered", run_id=str(run_id), version=registration.version)
    return registration


def activate(run_id: UUID, rollback: bool):
    registration = register(run_id)
    with Session(engine()) as db, db.begin():
        run = db.get(ModelRun, run_id)
        lock = int.from_bytes(bytes.fromhex(run.dataset_id)[:8], "big", signed=True)
        db.execute(select(func.pg_advisory_xact_lock(lock)))
        history = db.scalars(select(ModelActivation).where(
            ModelActivation.dataset_id == run.dataset_id,
        ).order_by(ModelActivation.created_at.desc(), ModelActivation.id.desc())).all()
        if history and history[0].run_id == run_id:
            return registration.version
        if rollback:
            if not any(event.run_id == run_id for event in history):
                raise ValueError("Rollback can only restore a previously activated run")
        else:
            comparison = run.manifest["comparison"]
            scores = comparison["mean_validation_mae"]
            candidate = scores[run.selected_model]
            baseline = scores["seasonal_naive"]
            if not (math.isfinite(candidate) and math.isfinite(baseline) and 0 <= candidate < baseline * .98):
                raise ValueError("Candidate must improve validation MAE by more than 2% over seasonal naive")
            if history:
                incumbent = db.get(ModelRun, history[0].run_id)
                incumbent_report = incumbent.manifest["comparison"]
                keys = ("train_through", "from", "through")
                def windows(report):
                    return [tuple(fold[key] for key in keys) for fold in report["validation"]]
                if windows(comparison) != windows(incumbent_report):
                    raise ValueError("Candidate and champion must use identical selection windows")
                if candidate >= incumbent_report["mean_validation_mae"][incumbent.selected_model]:
                    raise ValueError("Candidate does not improve validation MAE over the active champion")
        db.add(ModelActivation(
            id=uuid4(), dataset_id=run.dataset_id, run_id=run.id,
            registry_version=str(registration.version), action="rollback" if rollback else "promote",
            created_at=func.clock_timestamp(),
        ))
    emit("model_activation", run_id=str(run_id), version=str(registration.version), action="rollback" if rollback else "promote")
    return registration.version


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("register", "promote", "rollback"))
    parser.add_argument("run_id", type=UUID)
    args = parser.parse_args()
    result = register(args.run_id).version if args.action == "register" else activate(args.run_id, args.action == "rollback")
    print(args.run_id, "registry version", result)


if __name__ == "__main__":
    main()
