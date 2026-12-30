"""Visibility rules shared by archive, administrator and media readers."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Mapping

from sqlalchemy import and_, func, update

from .models import MediaObject, Message


def is_revoked(row: Any) -> bool:
    data = getattr(row, "extra_data", None)
    return str(getattr(row, "status", "") or "").lower() == "revoked" or (
        isinstance(data, Mapping) and str(data.get("revoked") or "").lower() in {"1", "true"}
    )


def expired(row: Any, now: datetime) -> bool:
    deadline = getattr(row, "retention_expires_at", None)
    if not isinstance(deadline, datetime):
        return False
    return (deadline if deadline.tzinfo else deadline.replace(tzinfo=UTC)) <= now


def content_visible(now: datetime):
    return and_(
        Message.retention_expires_at > now,
        Message.status != "revoked",
        func.coalesce(Message.extra_data["revoked"].astext, "false").not_in(("true", "1")),
    )


def redact_provider_message(db: Any, row: Message, now: datetime) -> None:
    """Keep only matching/receipt information. Do not rehydrate from old history."""
    metadata = row.extra_data or {}
    row.status = "revoked"
    row.body = None
    row.extra_data = {
        **{key: metadata[key] for key in (
            "source", "schema_version", "message_provider", "message_key", "message_sequence",
            "message_random", "client_message_id", "client_message_key", "canonical_message_id",
            "observed_at", "read_at", "is_peer_read", "raw_upstream_message_id",
            "raw_upstream_message_ids", "idempotency_key",
        ) if key in metadata},
        "revoked": True,
    }
    # Physical object deletion can lag (or fail); access is independently
    # denied by the message gate, including while the object is uploading.
    db.execute(
        update(MediaObject)
        .where(
            MediaObject.owner_user_id == row.owner_user_id,
            MediaObject.message_id == row.id,
            MediaObject.retention_expires_at > now,
        )
        .values(retention_expires_at=now)
        .execution_options(synchronize_session=False)
    )
