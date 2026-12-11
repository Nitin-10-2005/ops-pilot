from functools import cache
from pathlib import Path
from typing import Literal

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.db import engine
from backend.deployment import synthetic_mode, verify_demo
from backend.models import Dataset

router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get("/health")
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/ready")
def readiness() -> HealthResponse:
    try:
        with engine().connect() as connection:
            installed = set(MigrationContext.configure(connection).get_current_heads())
            if installed != migration_heads():
                raise HTTPException(status_code=503, detail="Database migration required")
            if synthetic_mode():
                verify_demo(connection)
            else:
                connection.execute(select(Dataset.id).limit(1))
    except (ValueError, SQLAlchemyError):
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return HealthResponse(status="ok")


@cache
def migration_heads() -> set[str]:
    config = Config(Path(__file__).resolve().parents[3] / "alembic.ini")
    return set(ScriptDirectory.from_config(config).get_heads())
