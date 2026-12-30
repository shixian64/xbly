"""Back off failed media deletes without releasing quota or blocking later rows."""
import sqlalchemy as sa
from alembic import op

revision = "20261230_0038"
down_revision = "20261230_0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("media_objects", sa.Column("delete_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("media_objects", sa.Column("delete_after", sa.DateTime(timezone=True)))
    op.add_column("media_objects", sa.Column("delete_lease_id", sa.Uuid()))
    op.create_index("ix_media_objects_delete_after", "media_objects", ["delete_after"])
    # Late archives must not block deletion of a message for another full retention period.
    op.execute("""
        UPDATE media_objects m SET retention_expires_at = msg.retention_expires_at
        FROM messages msg
        WHERE msg.id = m.message_id AND msg.owner_user_id = m.owner_user_id
            AND m.retention_expires_at > msg.retention_expires_at
    """)


def downgrade() -> None:
    op.drop_index("ix_media_objects_delete_after", table_name="media_objects")
    op.drop_column("media_objects", "delete_lease_id")
    op.drop_column("media_objects", "delete_after")
    op.drop_column("media_objects", "delete_attempts")
