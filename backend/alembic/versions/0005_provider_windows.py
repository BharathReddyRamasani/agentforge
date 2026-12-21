"""Rolling free provider budgets across sessions and workers."""
from alembic import op
import sqlalchemy as sa

revision = "0005_provider_windows"
down_revision = "0004_engineering_executions"
branch_labels = depends_on = None


def upgrade():
    op.create_table("provider_windows",
                    sa.Column("provider", sa.String(32), primary_key=True),
                    sa.Column("requests", sa.JSON(), nullable=False),
                    sa.Column("blocked_until", sa.Float(), nullable=False))


def downgrade():
    op.drop_table("provider_windows")
