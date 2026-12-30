"""Fence queued history reads independently of success and due timestamps."""
from alembic import op
import sqlalchemy as sa

revision = "20261230_0037"
down_revision = "20261230_0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sync_cursors", sa.Column("history_lease_id", sa.Uuid(), nullable=True))
    op.add_column("sync_cursors", sa.Column("history_lease_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("sync_cursors", "history_lease_until")
    op.drop_column("sync_cursors", "history_lease_id")
