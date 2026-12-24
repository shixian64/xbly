"""Opt in per user to the read-only moment task progress check.

Revision ID: 20261224_0032
Revises: 20261224_0031
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261224_0032"
down_revision = "20261224_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "moment_view_task_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "moment_view_task_enabled")
