"""Owner-scoped display numbers independent of storage IDs."""
from alembic import op
import sqlalchemy as sa

revision = "0006_project_numbers"
down_revision = "0005_provider_windows"
branch_labels = depends_on = None


def upgrade():
    op.add_column("projects", sa.Column("project_number", sa.Integer(), nullable=True))
    op.execute("""WITH numbered AS (SELECT id, row_number() OVER (PARTITION BY owner_id ORDER BY id) AS n FROM projects)
        UPDATE projects SET project_number = (SELECT n FROM numbered WHERE numbered.id = projects.id)""")
    op.create_index("uq_project_number", "projects", ["owner_id", "project_number"], unique=True)


def downgrade():
    op.drop_index("uq_project_number", table_name="projects")
    op.drop_column("projects", "project_number")
