"""Apply the PostgreSQL + pgvector schema."""
from alembic import op

revision = "001_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.db import get_conn

    with get_conn():
        pass
    op.execute("SELECT 1")


def downgrade() -> None:
    raise RuntimeError("Schema downgrade is not supported. Restore from backup.")
