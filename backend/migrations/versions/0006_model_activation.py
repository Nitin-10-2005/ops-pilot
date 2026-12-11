"""Store an append-only operational model activation history."""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "model_activations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("dataset_id", sa.String(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("registry_version", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["run_id", "dataset_id"], ["model_runs.id", "model_runs.dataset_id"]),
        sa.CheckConstraint("action IN ('promote', 'rollback')", name="ck_activation_action"),
    )
    op.create_index("ix_model_activations_dataset_id", "model_activations", ["dataset_id"])


def downgrade():
    op.drop_table("model_activations")
