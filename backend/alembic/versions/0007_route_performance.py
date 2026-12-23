"""Aggregate task-specific provider latency and reliability."""
import sqlalchemy as sa
from alembic import op

revision = "0007_route_performance"
down_revision = "0006_project_numbers"
branch_labels = depends_on = None


def upgrade():
    op.create_table("route_performance",
        sa.Column("task", sa.String(64), primary_key=True),
        sa.Column("provider", sa.String(32), primary_key=True),
        sa.Column("model", sa.String(128), primary_key=True),
        sa.Column("samples", sa.Integer(), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("latency", sa.Float(), nullable=False),
        sa.Column("penalty", sa.Float(), nullable=False),
        sa.Column("updated", sa.Float(), nullable=False))


def downgrade():
    op.drop_table("route_performance")
