"""Persist standalone scenarios and enforce one terminal audit event."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_scenarios",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.String(), nullable=False),
        sa.Column("series_id", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("assumptions", JSONB(), nullable=False),
        sa.Column("outcome", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["dataset_id", "series_id"], ["series.dataset_id", "series.id"]),
        sa.ForeignKeyConstraint(["run_id", "dataset_id"], ["model_runs.id", "model_runs.dataset_id"]),
    )
    op.create_index("ix_saved_scenarios_author_id", "saved_scenarios", ["author_id"])
    op.create_index(
        "uq_audit_terminal_decision", "audit_events", ["recommendation_id"], unique=True,
        postgresql_where=sa.text("action IN ('approved', 'rejected')"),
    )


def downgrade() -> None:
    op.drop_index("uq_audit_terminal_decision", table_name="audit_events")
    op.drop_table("saved_scenarios")
