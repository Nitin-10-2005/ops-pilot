"""Store optional forecast intervals alongside legacy point forecasts."""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("forecast_points", sa.Column("lower", sa.Double()))
    op.add_column("forecast_points", sa.Column("upper", sa.Double()))
    op.create_check_constraint(
        "ck_forecast_interval", "forecast_points",
        "(lower IS NULL AND upper IS NULL) OR "
        "(lower IS NOT NULL AND upper IS NOT NULL AND lower >= 0 AND lower <= units "
        "AND upper >= units AND upper < 'Infinity'::float)",
    )


def downgrade():
    op.drop_constraint("ck_forecast_interval", "forecast_points", type_="check")
    op.drop_column("forecast_points", "upper")
    op.drop_column("forecast_points", "lower")
