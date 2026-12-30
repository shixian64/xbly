"""JD conversation summaries. No network I/O, profile cache or session state."""

from __future__ import annotations

import math
from typing import Any, Mapping

from bbw_web import jd_messages
from bbw_web.conversation_state import conversation_time, provider_sequence


# Compute the revision once per row, for both duplicate selection and sorting.
_Revision = tuple[int, float, str]
_Summary = tuple[_Revision, dict[str, Any]]


def _summary(
    raw: Mapping[str, Any], account: str, observed_at: float, normalized_since: float | None,
) -> _Summary | None:
    pair = jd_messages.conversation_pair(raw, account, summary=True)
    if pair is None:
        return None
    sender, receiver, peer = pair
    if len(peer) > 128 or any(ord(char) < 33 for char in peer):
        return None

    timestamp = jd_messages.message_timestamp(raw)
    activity_time = conversation_time(timestamp)
    if normalized_since is not None and activity_time < normalized_since:
        return None
    sequence_raw = jd_messages.message_sequence(raw)
    sequence = provider_sequence(sequence_raw)
    message_id = jd_messages.message_id(raw)
    message_type = jd_messages.first(raw, ("type", "messageType", "message_type"), "TEXT")
    spec = jd_messages.message_format(message_type)
    raw_status = str(jd_messages.first(raw, ("status", "messageStatus", "message_status"), "") or "")
    recalled = jd_messages.is_recalled(message_type, raw_status)
    if recalled:
        text = "你撤回了一条消息" if sender == account else "对方撤回了一条消息"
    else:
        text = jd_messages.message_text(
            jd_messages.first(raw, ("content", "text", "body", "message"), "")
        )
        if not text:
            text = spec.preview
    reported_unread = jd_messages.number(
        jd_messages.first(raw, ("unreadCount", "unread_count", "unread", "unreadNum"), None),
        -1,
    )
    # An incomplete row is useful for its preview, but a missing counter
    # is not proof of a read and must never advance the session watermark.
    unread = max(0, reported_unread)
    if sender == account:
        peer_nick = jd_messages.message_text(
            jd_messages.first(raw, ("peerNickname", "toUserNickname", "partnerNickname"), "")
        )
        peer_avatar = str(
            jd_messages.first(raw, ("peerAvatar", "toUserAvatar", "partnerAvatar"), "") or ""
        )
    else:
        peer_nick = jd_messages.message_text(
            jd_messages.first(raw, ("fromUserNickname", "peerNickname", "partnerNickname", "nickname"), "")
        )
        peer_avatar = str(
            jd_messages.first(raw, ("fromUserAvatar", "peerAvatar", "partnerAvatar", "avatar"), "") or ""
        )
    item = {
        # Keep the conversation key stable even when the latest message id
        # changes between refreshes.
        "id": f"C2C{peer}",
        "conversation_id": f"C2C{peer}",
        "conversation_type": "C2C",
        "conversation_user": peer,
        "peer_id": peer,
        "nickname": peer_nick or peer,
        "avatar": peer_avatar,
        "content": text,
        "last_message": text,
        "timestamp": timestamp,
        "preview_timestamp": timestamp,
        "activity_sequence": str(sequence_raw or ""),
        "preview_sequence": str(sequence_raw or ""),
        "from_user_id": sender,
        "to_user_id": receiver,
        "msg_uid": message_id,
        "message_id": message_id,
        "message_key": message_id,
        "msg_key": message_id,
        "object_name": spec.object_name,
        "channel_type": "C2C",
        "message_type": str(message_type or "TEXT"),
        "unread_count": unread,
        "unread_observed_at": observed_at,
        "unread_authoritative": reported_unread >= 0,
        "preview_source": "jd_chat",
        "preview_revoked": recalled,
        "preview_message_id": message_id,
        "preview_authoritative": True,
        "preview_timestamp_inferred": False,
        "source": "jd_chat",
        "provider": "jd-chat",
        "status": raw_status,
        "is_pinned": bool(raw.get("isPinned") is True or raw.get("is_pinned") is True),
        "pinned_at": jd_messages.number(jd_messages.first(raw, ("pinnedAt", "pinned_at"), 0), 0),
    }
    return (sequence, activity_time, message_id), item


def _latest(previous: _Summary, incoming: _Summary) -> _Summary:
    previous_key, old = previous
    current_key, new = incoming
    # A recall for the same message is terminal, even if clocks disagree.
    same_message = current_key == previous_key or (
        new["message_id"] and new["message_id"] == old["message_id"]
    )
    if same_message and new["preview_revoked"] != old["preview_revoked"]:
        return incoming if new["preview_revoked"] else previous
    if current_key > previous_key:
        return incoming
    if current_key == previous_key:
        if not old["last_message"] and new["last_message"]:
            old["last_message"] = old["content"] = new["last_message"]
        old["unread_count"] = max(old["unread_count"], new["unread_count"])
        old["unread_authoritative"] |= new["unread_authoritative"]
    return previous


def conversation_envelope(
    result: Any, account_uid: str, *, observed_at: float, activity_since: float | None = None,
) -> dict[str, Any]:
    """Project one latest message per peer, not a mixture of different revisions."""
    if not jd_messages.result_ok(result):
        raise RuntimeError("JD conversations unavailable")

    account = jd_messages.uid(account_uid)
    if not account:
        raise RuntimeError("authenticated JD account is missing")
    payload = jd_messages.result_data(result)
    rows = jd_messages.collection_rows(payload)
    size = jd_messages.verified_collection_size(payload, require_complete=True)
    if not rows and size != 0:
        # A proxy's HTML page, damaged JSON or an unknown schema is not
        # evidence that the account has no conversations.
        raise RuntimeError("JD conversation collection unavailable")
    normalized_since: float | None = None
    if activity_since is not None:
        try:
            normalized_since = float(activity_since)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("invalid conversation activity boundary") from None
        if not math.isfinite(normalized_since) or normalized_since <= 0:
            raise ValueError("invalid conversation activity boundary")

    complete = normalized_since is None and size == len(rows)
    by_peer: dict[str, _Summary] = {}
    for raw in rows:
        summary = _summary(raw, account, observed_at, normalized_since)
        if summary is None:
            complete = False
            continue
        peer = summary[1]["peer_id"]
        previous = by_peer.get(peer)
        by_peer[peer] = summary if previous is None else _latest(previous, summary)

    # Filtering out old conversations is legitimate. Dropping every row
    # because it belongs to another account is not a successful refresh.
    if rows and not by_peer and (
        normalized_since is None
        or not any(jd_messages.conversation_pair(row, account, summary=True) for row in rows)
    ):
        raise RuntimeError("JD conversation participants unavailable")

    ordered = sorted(by_peer.values(), key=lambda summary: summary[0], reverse=True)
    items = [item for _, item in ordered]
    return {
        "ok": True,
        "items": items,
        "list": items,
        "count": len(items),
        "entity": "conversation",
        "status": 200,
        "source": "jd_chat",
        "provider": "jd-chat",
        "snapshot_complete": complete,
    }
