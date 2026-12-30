"""Bind legacy conversation previews to an owner-specific retention deadline."""
from alembic import op

revision = "20261230_0036"
down_revision = "20261230_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Never choose an arbitrary row on an ambiguous old identity. Cap each
    # summary by its owner's policy, even if no physical message remains.
    op.execute("""
        WITH deadlines AS (
          SELECT c.id,
            least(coalesce(c.last_message_at, c.created_at, now()), now())
              + make_interval(days => u.chat_retention_days) AS policy_deadline,
            linked.expiry, linked.revoked
          FROM conversations c JOIN users u ON u.id = c.owner_user_id
          LEFT JOIN LATERAL (
            SELECT min(m.retention_expires_at) AS expiry,
                   bool_or(m.status = 'revoked' OR m.metadata ->> 'revoked' IN ('true', '1')) AS revoked
            FROM messages m
            WHERE m.conversation_id = c.id AND m.owner_user_id = c.owner_user_id
              AND m.upstream_message_id = coalesce(nullif(c.metadata ->> 'preview_message_id', ''),
                                                    c.metadata ->> 'last_message_id')
              AND (coalesce(c.metadata ->> 'preview_provider', '') = '' OR
                   m.archive_channel = replace(c.metadata ->> 'preview_provider', '_', '-'))
          ) linked ON TRUE
          WHERE c.metadata ? 'last_message' AND NOT c.metadata ? 'preview_expires_at'
        )
        UPDATE conversations c SET metadata =
          (CASE
             WHEN least(d.expiry, d.policy_deadline) <= now() THEN c.metadata - 'last_message' - 'content'
             WHEN d.revoked THEN (c.metadata - 'content') ||
                  jsonb_build_object('preview_revoked', TRUE, 'last_message', '消息已撤回')
             ELSE c.metadata END)
          || jsonb_build_object('preview_expires_at',
              to_char(least(d.expiry, d.policy_deadline) AT TIME ZONE 'UTC',
                      'YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"'),
              'preview_origin', CASE WHEN d.expiry IS NULL THEN 'summary' ELSE 'message' END)
        FROM deadlines d WHERE c.id = d.id
    """)


def downgrade() -> None:
    # Additive metadata is understood as opaque JSON by older releases.
    # Downgrading must not resurrect expired previews or extend deadlines.
    pass
