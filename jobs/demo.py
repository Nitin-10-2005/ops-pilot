"""Provision and idempotently publish the independently generated demo."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import engine
from backend.deployment import require_demo_location
from backend.models import ModelRun
from jobs.publish import publish
from jobs.synthetic import seed
from jobs.train import train


def main() -> None:
    require_demo_location()
    with Session(engine()) as db, db.begin():
        # A separate lock covers the full train/publish lifecycle.
        db.execute(select(func.pg_advisory_xact_lock(2202202)))
        dataset_id = seed()
        run_id = db.scalar(select(ModelRun.id).where(ModelRun.dataset_id == dataset_id)
                           .order_by(ModelRun.created_at.desc()).limit(1))
        if run_id is None:
            run_id, _ = train(dataset_id)
        print(f"Synthetic run {run_id} has {publish(run_id)} forecast points")


if __name__ == "__main__":
    main()
