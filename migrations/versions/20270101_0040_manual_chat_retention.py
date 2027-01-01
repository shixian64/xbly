"""Keep active ordinary conversations and their files until manual removal."""
from alembic import op
import sqlalchemy as sa

revision = "20270101_0040"
down_revision = "20261230_0039"
branch_labels = None
depends_on = None

# Frozen policy for this revision. Keep NOT NULL, existing indexes and old
# readers usable throughout a blue/green rollout. Never extend expired rows.
_HOLD = "9999-01-01T00:00:00.000000+00:00"
_FLASH = "('flash', 'flash_photo', 'flash_image')"
_ORDINARY = f"""
    m.retention_expires_at > now() AND m.retention_expires_at < CAST(:hold AS timestamptz)
    AND lower(m.status) NOT IN ('revoked', 'recalled', 'deleted', 'removed', 'expired')
    AND lower(m.message_type) NOT IN {_FLASH}
    AND coalesce(m.metadata ->> 'flash_id', '') = ''
    AND coalesce(m.metadata ->> 'flash_unique_id', '') = ''
    AND lower(coalesce(m.metadata ->> 'flash', 'false')) NOT IN ('true', '1')
    AND lower(coalesce(m.metadata ->> 'revoked', 'false')) NOT IN ('true', '1')
    AND lower(coalesce(m.metadata ->> 'deleted', 'false')) NOT IN ('true', '1')
"""


def reconcile(db) -> dict[str, int]:
    """Safe to repeat after the last old writer stops; return counts only."""
    changes = {}
    db.execute(sa.text("SET LOCAL lock_timeout = '5s'"))

    def apply(table, statement):
        changes[table] = db.execute(
            sa.text(statement), {"hold": _HOLD},
        ).rowcount

    apply("chat_messages", f"""
        UPDATE chat_messages m SET retention_expires_at = CAST(:hold AS timestamptz)
        WHERE {_ORDINARY} AND NOT EXISTS (
            SELECT 1 FROM media_attachments a
            WHERE a.message_id = m.id AND (a.flash OR a.status <> 'sent')
        )
    """)
    apply("messages", f"""
        UPDATE messages m SET retention_expires_at = CAST(:hold AS timestamptz)
        WHERE {_ORDINARY}
    """)
    apply("media_objects", f"""
        UPDATE media_objects o SET retention_expires_at = CAST(:hold AS timestamptz)
        FROM messages m
        WHERE m.id = o.message_id AND m.owner_user_id = o.owner_user_id
          AND m.retention_expires_at = CAST(:hold AS timestamptz)
          AND o.retention_expires_at > now() AND o.retention_expires_at < CAST(:hold AS timestamptz)
          AND o.status IN ('available', 'pending', 'uploading')
          AND o.deleted_at IS NULL AND o.delete_lease_id IS NULL
          AND lower(o.kind) NOT IN {_FLASH}
          AND coalesce(o.metadata ->> 'flash_id', '') = ''
          AND coalesce(o.metadata ->> 'flash_unique_id', '') = ''
          AND lower(coalesce(o.metadata ->> 'flash', 'false')) NOT IN ('true', '1')
          AND lower(coalesce(o.metadata ->> 'reported_kind', '')) NOT IN {_FLASH}
    """)
    apply("media_assets", """
        UPDATE media_assets s SET expires_at = CAST(:hold AS timestamptz)
        WHERE s.status = 'available'
          AND (s.expires_at IS NULL OR (s.expires_at > now() AND s.expires_at < CAST(:hold AS timestamptz)))
          AND EXISTS (
              SELECT 1 FROM media_attachments a
              JOIN chat_messages m ON m.id = a.message_id AND m.thread_id = a.thread_id
              WHERE a.asset_id = s.id AND a.sender_user_id = s.owner_user_id
                AND m.sender_user_id = a.sender_user_id AND a.status = 'sent' AND NOT a.flash
                AND m.retention_expires_at = CAST(:hold AS timestamptz)
          )
    """)
    # Match the owner AND the visible preview identity. Ambiguous mixed matches,
    # unlinked summaries and missing/invalid clocks keep their old deadline.
    apply("conversations", """
        UPDATE conversations c SET metadata = jsonb_set(
            c.metadata, '{preview_expires_at}', to_jsonb(to_char(
                CAST(:hold AS timestamptz) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"'
            ))
        )
        WHERE c.metadata ? 'last_message'
          AND lower(coalesce(c.metadata ->> 'preview_revoked', 'false')) NOT IN ('true', '1')
          AND CASE WHEN c.metadata ->> 'preview_expires_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T'
                       AND pg_input_is_valid(c.metadata ->> 'preview_expires_at', 'timestamptz')
              THEN (c.metadata ->> 'preview_expires_at')::timestamptz > now()
               AND (c.metadata ->> 'preview_expires_at')::timestamptz < CAST(:hold AS timestamptz)
              ELSE false END
          AND (
              SELECT bool_and(m.retention_expires_at = CAST(:hold AS timestamptz))
              FROM messages m
              WHERE m.conversation_id = c.id AND m.owner_user_id = c.owner_user_id
                AND (coalesce(c.metadata ->> 'preview_provider', '') = '' OR
                     replace(c.metadata ->> 'preview_provider', '_', '-') = m.archive_channel)
                AND coalesce(nullif(c.metadata ->> 'preview_message_id', ''), c.metadata ->> 'last_message_id')
                    IN (m.upstream_message_id, nullif(m.metadata ->> 'raw_upstream_message_id', ''))
          )
    """)
    return changes


def upgrade() -> None:
    reconcile(op.get_bind())


def downgrade() -> None:
    # Dropping the hold could immediately erase real archives. No schema
    # changed; expiry must be re-enabled by an explicit operator decision.
    pass


if __name__ == "__main__":
    from bbw_prod.db import session_scope

    with session_scope() as session:
        if session.scalar(sa.text("SELECT version_num FROM alembic_version")) != revision:
            raise SystemExit("run only after upgrading to " + revision)
        result = reconcile(session.connection())
    print(result)
