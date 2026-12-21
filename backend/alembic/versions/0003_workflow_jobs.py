"""Persist submitted work independently of the Redis wake-up queue."""

import sqlalchemy as sa
from alembic import op

revision = "0003_workflow_jobs"
down_revision = "0002_prototype_validations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("workflow_jobs",
        sa.Column("lease", sa.String(64), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_workflow_jobs_project_id", "workflow_jobs", ["project_id"])
    op.create_index("ix_workflow_jobs_status", "workflow_jobs", ["status"])


def downgrade():
    op.drop_table("workflow_jobs")
