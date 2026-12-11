from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from backend.deployment import synthetic_mode
from backend.domain_errors import NotFound
from backend.models import Account, Dataset, ModelActivation, ModelRun, Recommendation
from backend.security import Actor, Db, roles

router = APIRouter(prefix="/operations", tags=["operations"])
Manager = Annotated[Account, Depends(roles("manager"))]


@router.get("/runs/{run_id}")
def run_details(run_id: UUID, db: Db, actor: Actor):
    run = db.get(ModelRun, run_id)
    if run is None:
        raise NotFound("Run not found")
    dataset = db.get(Dataset, run.dataset_id)
    changes = db.scalars(select(ModelActivation).where(
        ModelActivation.dataset_id == run.dataset_id,
    ).order_by(ModelActivation.created_at.desc(), ModelActivation.id.desc()).limit(20))
    return {
        "dataset": {
            "id": dataset.id, "source": dataset.manifest.get("source"),
            "first_date": dataset.first_date, "last_date": dataset.last_date,
            "series_count": dataset.series_count, "row_count": dataset.row_count,
            "profile": dataset.manifest.get("profile", "baseline"),
        },
        "quality": run.manifest.get("data_quality"),
        "monitoring": run.manifest.get("monitoring"),
        "resources": run.manifest.get("resources"),
        "importance": run.manifest.get("importance"),
        "validation": run.manifest.get("comparison", {}).get("validation", []),
        "holdout_status": run.manifest.get("comparison", {}).get("holdout", {}).get("status"),
        "groups": {
            model: info.get("by_group")
            for model, info in run.manifest.get("comparison", {}).get("holdout", {}).get("diagnostics", {}).items()
            if info.get("by_group") is not None
        },
        "activations": [
            {"run_id": change.run_id, "version": change.registry_version,
             "action": change.action, "created_at": change.created_at}
            for change in changes
        ],
    }


@router.get("/administration")
def administration(db: Db, actor: Manager):
    role_counts = db.execute(select(Account.role, func.count()).where(
        Account.enabled.is_(True)
    ).group_by(Account.role))
    counts = {role: count for role, count in role_counts}
    pending = db.scalar(select(func.count()).select_from(Recommendation).where(
        Recommendation.status == "pending",
    ))
    return {"enabled_accounts_by_role": counts, "pending_recommendations": pending,
            "data_policy": ("Independent synthetic demo." if synthetic_mode()
                            else "Private workspace. M5 redistribution is gated.")}
