"""Isolated execution audit and per-lease assignment fence."""
import sqlalchemy as sa
from alembic import op

revision = "0004_engineering_executions"
down_revision = "0003_workflow_jobs"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "engineering_executions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("lease", sa.String(64), sa.ForeignKey("workflow_jobs.lease", ondelete="CASCADE"), nullable=False),
        sa.Column("assignment", sa.String(64), nullable=False),
        sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", sa.Integer, sa.ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent", sa.String(64), nullable=False),
        sa.Column("workspace_id", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(128)),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("retries", sa.Integer, nullable=False),
        sa.Column("calls", sa.Integer, nullable=False),
        sa.Column("tools", sa.JSON, nullable=False),
        sa.Column("artifacts", sa.JSON, nullable=False),
        sa.Column("error", sa.String(128)),
        sa.UniqueConstraint("lease", "assignment"),
    )
    op.create_index("ix_engineering_executions_project_id", "engineering_executions", ["project_id"])


def downgrade():
    op.drop_table("engineering_executions")
