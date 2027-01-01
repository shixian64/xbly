"""Visibility rules shared by archive, administrator and media readers."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Mapping

from sqlalchemy import and_, func, select, update

from .chat_retention import is_manual, revoke_deadline
from .models import ChatMessage, Conversation, MediaObject, Message, User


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


def content_visible(now: datetime, *, model: type[Message] | type[ChatMessage] = Message):
    return and_(
        model.retention_expires_at > now,
        func.lower(model.status).not_in(("deleted", "removed", "expired", "revoked")),
        func.lower(func.coalesce(model.extra_data["revoked"].astext, "false")).not_in(("true", "1")),
        func.lower(func.coalesce(model.extra_data["deleted"].astext, "false")).not_in(("true", "1")),
    )


def recalled_preview(metadata: Mapping[str, Any], deadline: datetime) -> dict[str, Any]:
    result = {**metadata, "preview_revoked": True, "last_message": "消息已撤回"}
    result.pop("content", None)
    if str(metadata.get("preview_expires_at", "")).startswith("9999-"):
        result["preview_expires_at"] = deadline.astimezone(UTC).isoformat(timespec="microseconds")
    return result


def release_local_holds(
    db: Any, canonical: ChatMessage, projections: list[Message], *, provider: str,
) -> None:
    """Restore the participant-specific recall windows and redact only matching previews."""
    owners = {row.owner_user_id for row in projections}
    if is_manual(canonical.retention_expires_at) or any(is_manual(p.retention_expires_at) for p in projections):
        days = dict(db.execute(
            select(User.id, User.chat_retention_days).where(User.id.in_(owners))
        ).all())
        canonical.retention_expires_at = revoke_deadline(
            canonical.retention_expires_at, canonical.occurred_at, max(days.values(), default=180),
        )
        for row in projections:
            row.retention_expires_at = revoke_deadline(
                row.retention_expires_at, row.occurred_at, days.get(row.owner_user_id, 180),
            )
    deadlines = {row.owner_user_id: row.retention_expires_at for row in projections}
    conversations = db.scalars(
        select(Conversation).where(
            Conversation.provider == provider,
            Conversation.upstream_conversation_id == f"{provider}:{canonical.thread_id}",
        ).order_by(Conversation.id).with_for_update().execution_options(populate_existing=True)
    )
    for conversation in conversations:
        metadata = conversation.extra_data or {}
        preview_id = str(metadata.get("preview_message_id") or metadata.get("last_message_id") or "")
        if preview_id == str(canonical.id) or (not preview_id and conversation.last_message_at == canonical.occurred_at):
            deadline = deadlines.get(conversation.owner_user_id, canonical.retention_expires_at)
            conversation.extra_data = {
                **recalled_preview(metadata, deadline), "last_message_id": str(canonical.id),
            }


def redact_provider_message(db: Any, row: Message, now: datetime, *, days: int = 180) -> None:
    """Keep only matching/receipt information. Do not rehydrate from old history."""
    metadata = row.extra_data or {}
    row.status = "revoked"
    if is_manual(getattr(row, "retention_expires_at", None)):
        row.retention_expires_at = revoke_deadline(row.retention_expires_at, row.occurred_at, days)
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
