from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    store_id: Mapped[str]
    series_count: Mapped[int]
    row_count: Mapped[int]
    first_date: Mapped[date]
    last_date: Mapped[date]
    manifest: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Series(Base):
    __tablename__ = "series"

    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), primary_key=True)
    id: Mapped[str] = mapped_column(primary_key=True)
    item_id: Mapped[str]
    store_id: Mapped[str]
    department_id: Mapped[str]
    category_id: Mapped[str]
    state_id: Mapped[str]


class ModelRun(Base):
    __tablename__ = "model_runs"
    __table_args__ = (UniqueConstraint("id", "dataset_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    origin: Mapped[date]
    selected_model: Mapped[str]
    manifest: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ForecastPoint(Base):
    __tablename__ = "forecast_points"
    __table_args__ = (
        ForeignKeyConstraint(["run_id", "dataset_id"], ["model_runs.id", "model_runs.dataset_id"]),
        ForeignKeyConstraint(["dataset_id", "series_id"], ["series.dataset_id", "series.id"]),
        CheckConstraint("units >= 0 AND units < 'Infinity'::float", name="ck_forecast_finite_nonnegative"),
        CheckConstraint(
            "(lower IS NULL AND upper IS NULL) OR "
            "(lower IS NOT NULL AND upper IS NOT NULL AND lower >= 0 AND lower <= units "
            "AND upper >= units AND upper < 'Infinity'::float)",
            name="ck_forecast_interval",
        ),
    )

    run_id: Mapped[UUID] = mapped_column(primary_key=True)
    model: Mapped[str] = mapped_column(primary_key=True)
    series_id: Mapped[str] = mapped_column(primary_key=True)
    target_date: Mapped[date] = mapped_column(primary_key=True)
    dataset_id: Mapped[str]
    units: Mapped[float]
    lower: Mapped[float | None]
    upper: Mapped[float | None]


class ModelActivation(Base):
    __tablename__ = "model_activations"
    __table_args__ = (
        ForeignKeyConstraint(["run_id", "dataset_id"], ["model_runs.id", "model_runs.dataset_id"]),
        CheckConstraint("action IN ('promote', 'rollback')", name="ck_activation_action"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    dataset_id: Mapped[str] = mapped_column(index=True)
    run_id: Mapped[UUID]
    registry_version: Mapped[str]
    action: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (CheckConstraint("role IN ('analyst', 'manager')", name="ck_account_role"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str]
    role: Mapped[str]
    enabled: Mapped[bool] = mapped_column(server_default="true")


class LoginSession(Base):
    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class LoginLimit(Base):
    __tablename__ = "login_limits"

    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    attempts: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Recommendation(Base):
    __tablename__ = "recommendations"
    __table_args__ = (
        ForeignKeyConstraint(["dataset_id", "series_id"], ["series.dataset_id", "series.id"]),
        ForeignKeyConstraint(["run_id", "dataset_id"], ["model_runs.id", "model_runs.dataset_id"]),
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_recommendation_status"),
        CheckConstraint("quantity > 0", name="ck_recommendation_positive_quantity"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    run_id: Mapped[UUID]
    dataset_id: Mapped[str]
    series_id: Mapped[str]
    model: Mapped[str]
    quantity: Mapped[int]
    status: Mapped[str]
    assumptions: Mapped[dict] = mapped_column(JSONB)
    outcome: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SavedScenario(Base):
    __tablename__ = "saved_scenarios"
    __table_args__ = (
        ForeignKeyConstraint(["dataset_id", "series_id"], ["series.dataset_id", "series.id"]),
        ForeignKeyConstraint(["run_id", "dataset_id"], ["model_runs.id", "model_runs.dataset_id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    run_id: Mapped[UUID]
    dataset_id: Mapped[str]
    series_id: Mapped[str]
    model: Mapped[str]
    assumptions: Mapped[dict] = mapped_column(JSONB)
    outcome: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint("action IN ('submitted', 'approved', 'rejected')", name="ck_audit_action"),
        UniqueConstraint("recommendation_id", "action"),
        Index(
            "uq_audit_terminal_decision", "recommendation_id", unique=True,
            postgresql_where=text("action IN ('approved', 'rejected')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    recommendation_id: Mapped[UUID] = mapped_column(ForeignKey("recommendations.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    action: Mapped[str]
    reason: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
