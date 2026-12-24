"""Store the independent chat session separately from public user profiles.

Revision ID: 20261224_0031
Revises: 20261219_0030
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261224_0031"
down_revision = "20261219_0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Metadata only: backfill is a separate, explicit, application-level step.
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "external_accounts",
        sa.Column("jd_chat_token_encrypted", postgresql.JSONB(none_as_null=True), nullable=True),
    )


def downgrade() -> None:
    # Old application versions can run against the additive schema. Never
    # expose or silently destroy a migrated credential during rollback.
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("LOCK TABLE external_accounts IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$
      BEGIN
        IF EXISTS (SELECT 1 FROM external_accounts WHERE jd_chat_token_encrypted IS NOT NULL)
        THEN RAISE EXCEPTION 'chat credentials still present; retain the additive schema';
        END IF;
      END $$""")
    op.drop_column("external_accounts", "jd_chat_token_encrypted")
