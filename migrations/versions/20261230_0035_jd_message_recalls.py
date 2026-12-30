"""Remember JD recalls received before the corresponding history page."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "20261230_0035"
down_revision = "20261230_0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "jd_message_recalls",
        sa.Column("owner_user_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("external_account_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("upstream_message_id", sa.String(256), primary_key=True),
        sa.Column("sender_uid", sa.String(128), primary_key=True),
        sa.Column("recipient_uid", sa.String(128), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["external_account_id", "owner_user_id"], ["external_accounts.id", "external_accounts.user_id"],
            ondelete="CASCADE", name="fk_jd_message_recalls_account_owner",
        ),
    )
    op.create_index("ix_jd_message_recalls_expiry", "jd_message_recalls", ["expires_at"])


def downgrade() -> None:
    op.drop_table("jd_message_recalls")
