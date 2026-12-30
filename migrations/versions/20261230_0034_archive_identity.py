"""Scope native message IDs by participants, direction and transport.

An insert/update trigger covers rolling writers that only populate metadata.
Backfill just the JD subset, without a generated-column rewrite of every body. Keep the constraint name used by ON CONFLICT in both releases.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261230_0034"
down_revision = "20261230_0033"
branch_labels = None
depends_on = None

NAME = "uq_messages_owner_source"


def upgrade() -> None:
    op.add_column("messages", sa.Column(
        "archive_channel", sa.String(16), nullable=False, server_default="tim",
    ))
    op.execute("""
        CREATE FUNCTION message_archive_channel() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.archive_channel := CASE
                WHEN lower(NEW.metadata ->> 'message_provider') IN ('jd-chat', 'jd_chat')
                  OR (NEW.metadata ->> 'source' = 'rest' AND substr(NEW.metadata ->> 'idempotency_key', 1, 8) = 'jd-send:')
                THEN 'jd-chat' ELSE 'tim' END;
            RETURN NEW;
        END $$;
    """)
    op.execute("""
        CREATE TRIGGER message_archive_channel_trigger
        BEFORE INSERT OR UPDATE OF metadata, archive_channel ON messages
        FOR EACH ROW EXECUTE FUNCTION message_archive_channel()
    """)
    op.execute("""
        UPDATE messages SET archive_channel = 'jd-chat'
        WHERE lower(metadata ->> 'message_provider') IN ('jd-chat', 'jd_chat')
           OR (metadata ->> 'source' = 'rest' AND substr(metadata ->> 'idempotency_key', 1, 8) = 'jd-send:')
    """)
    op.drop_constraint(NAME, "messages", type_="unique")
    op.create_unique_constraint(NAME, "messages", [
        "owner_user_id", "conversation_id", "direction", "provider", "archive_channel", "upstream_message_id",
    ])


def downgrade() -> None:
    # Never resolve legitimate collisions by deleting either conversation.
    conflict = op.get_bind().scalar(sa.text(
        "SELECT 1 FROM messages GROUP BY owner_user_id, provider, upstream_message_id HAVING count(*) > 1 LIMIT 1"
    ))
    if conflict:
        raise RuntimeError("archive contains scoped IDs that cannot be represented by the old schema")
    op.drop_constraint(NAME, "messages", type_="unique")
    op.create_unique_constraint(NAME, "messages", ["owner_user_id", "provider", "upstream_message_id"])
    op.execute("DROP TRIGGER message_archive_channel_trigger ON messages")
    op.execute("DROP FUNCTION message_archive_channel()")
    op.drop_column("messages", "archive_channel")
