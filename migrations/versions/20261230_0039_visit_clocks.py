"""Retain visitor records by their original provider clock, not re-import time."""
from datetime import UTC, datetime, timedelta, timezone

from alembic import op
import sqlalchemy as sa

revision = "20261230_0039"
down_revision = "20261230_0038"
branch_labels = None
depends_on = None


def _visit_at(values, now):
    # Frozen equivalent of social_notices.visit_time_ms for old snapshot cards.
    for value in values:
        text = str(value or "").strip()
        try:
            if text.isascii() and text.isdecimal() and len(text) in (10, 13):
                stamp = datetime.fromtimestamp(int(text) / (1000 if len(text) == 13 else 1), UTC)
            else:
                stamp = datetime.fromisoformat(text.replace("/", "-").replace("Z", "+00:00"))
                if not stamp.tzinfo:
                    stamp = stamp.replace(tzinfo=timezone(timedelta(hours=8)))
            if datetime(2000, 1, 1, tzinfo=UTC) <= stamp <= now + timedelta(minutes=5):
                return stamp
        except (ValueError, OSError, OverflowError):
            continue
    return None


def _backfill(table, data, predicate, fallback):
    # Keyset batches read only clocks, never full cards. Keep historical event
    # IDs, occurred_at and insertion times untouched.
    db = op.get_bind()
    now = db.scalar(sa.text("SELECT now()"))
    clocks = ", ".join(
        f"{data}->'profile'->>'{key}'" for key in
        ("visit_time", "custom_time", "timestamp", "time", "created_at")
    )
    last = None
    while True:
        after = "AND id > :last" if last is not None else ""
        rows = db.execute(sa.text(f"""
            SELECT id, {fallback}, {data}->>'visit_ms', {clocks},
                   {data}->>'last_seen_at', {data}->>'last_event_at'
            FROM {table} WHERE provider = 'beibeiwu' AND ({predicate}) {after}
            ORDER BY id LIMIT 500
        """), {"last": last} if last is not None else {}).all()
        if not rows:
            break
        db.execute(sa.text(f"UPDATE {table} SET visit_observed_at = :at WHERE id = :id"), [
            {"at": _visit_at(row[2:], now) or row[1], "id": row[0]} for row in rows
        ])
        last = rows[-1][0]


def upgrade() -> None:
    for table in ("activity_events", "relationships"):
        op.add_column(table, sa.Column("visit_observed_at", sa.DateTime(timezone=True)))
    _backfill(
        "activity_events", "details",
        "event_type IN ('social.visit.received', 'social.visit.sent') AND upstream_event_id LIKE 'snapshot:%'",
        "occurred_at",
    )
    _backfill("relationships", "metadata", "kind IN ('visitor', 'profile_view')", "updated_at")
    op.create_index("ix_activity_events_visit_clock", "activity_events", ["provider", "event_type", "occurred_at"])
    op.create_index("ix_relationships_visit_clock", "relationships", ["provider", "kind", "visit_observed_at"])


def downgrade() -> None:
    op.drop_index("ix_relationships_visit_clock", table_name="relationships")
    op.drop_index("ix_activity_events_visit_clock", table_name="activity_events")
    for table in ("activity_events", "relationships"):
        op.drop_column(table, "visit_observed_at")
