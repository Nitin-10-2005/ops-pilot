import os
from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.orm import Session


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url and (user := os.environ.get("OPSPILOT_DATABASE_USER")):
        url = URL.create(
            "postgresql+psycopg", username=user, password=os.environ["OPSPILOT_DATABASE_PASSWORD"],
            host="postgres", database=os.environ.get("OPSPILOT_DATABASE_NAME", "opspilot"),
        ).render_as_string(hide_password=False)
    if not url or make_url(url).drivername != "postgresql+psycopg":
        raise ValueError("DATABASE_URL must use postgresql+psycopg")
    return url


@lru_cache(maxsize=1)
def engine() -> Engine:
    return create_engine(database_url(), pool_pre_ping=True, connect_args={"connect_timeout": 3})


def data_dir() -> Path:
    return Path(os.environ.get("OPSPILOT_DATA_DIR", "data")).resolve()


def db_session():
    with Session(engine()) as session:
        yield session
