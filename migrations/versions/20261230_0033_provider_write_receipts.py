"""Reserve provider writes before dispatch; never persist payee details."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "20261230_0033"
down_revision = "20261224_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "provider_write_receipts",
        sa.Column("id", UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("external_account_id", UUID(), sa.ForeignKey("external_accounts.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("request_id", UUID(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("state", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("objects_encrypted", JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("external_account_id", "request_id", name="uq_provider_write_request"),
        sa.CheckConstraint("state IN ('pending','accepted','rejected')", name="provider_write_state"),
    )
    op.create_index(
        "uq_provider_pending_withdrawal", "provider_write_receipts", ["external_account_id"], unique=True,
        postgresql_where=sa.text("kind = 'withdrawal' AND state = 'pending'"),
    )


def downgrade() -> None:
    op.drop_table("provider_write_receipts")
