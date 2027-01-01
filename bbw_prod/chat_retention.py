"""Archive policy. A manual hold is distinct from access URLs and upload leases."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

# Keep the existing NOT NULL timestamps, retention indexes and old readers
# compatible. January leaves room for timezone conversion even in year 9999.
MANUAL_RETENTION_AT = datetime(9999, 1, 1, tzinfo=UTC)
MANUAL_PREVIEW_DEADLINE = MANUAL_RETENTION_AT.isoformat(timespec="microseconds")
FLASH_TYPES = frozenset({"flash", "flash_photo", "flash_image"})


def is_manual(deadline: datetime | None) -> bool:
    if not isinstance(deadline, datetime):
        return False
    return (deadline if deadline.tzinfo else deadline.replace(tzinfo=UTC)) >= MANUAL_RETENTION_AT


def chat_deadline(
    occurred_at: datetime,
    days: int,
    *,
    now: datetime,
    message_type: str = "text",
    revoked: bool = False,
) -> datetime:
    """Hold ordinary, still-valid messages; never re-admit expired history."""
    original = min(occurred_at, now) + timedelta(days=max(1, int(days)))
    if original <= now or revoked or message_type.lower() in FLASH_TYPES:
        return original
    return MANUAL_RETENTION_AT


def projection_deadline(occurred_at: datetime, canonical_deadline: datetime, days: int) -> datetime:
    """Keep the per-participant clock for flash and old finite records."""
    if is_manual(canonical_deadline):
        return MANUAL_RETENTION_AT
    return min(canonical_deadline, occurred_at + timedelta(days=days))


def revoke_deadline(deadline: datetime, occurred_at: datetime, days: int) -> datetime:
    """Revocation removes the automatic hold, not the recall tombstone."""
    if is_manual(deadline):
        return occurred_at + timedelta(days=max(1, days))
    return deadline
