"""Shared conversation projections and read receipt boundaries."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from typing import Any, Mapping

from bbw_prod.message_visibility import expired
from bbw_web.tim_identity import sequence_marker, wire_ids

SYSTEM_CUSTOMER_SERVICE_UID = "1"


def read_sequences_for_peers(request: Any, peers: list[str]) -> dict[str, int]:
    """The API and its delayed event worker must use the same frozen snapshot."""
    if not isinstance(request, Mapping):
        return {}
    batch = request.get("read_sequences")
    requested = request.get("peers")
    if isinstance(requested, list):
        distinct = {str(p or "").strip() for p in requested[:100] if str(p or "").strip()}
        single = distinct.pop() if len(distinct) == 1 else ""
    else:
        single = str(request.get("peer") or request.get("uid") or request.get("to") or "").strip()
    marks = {}
    for peer in peers[:100]:
        seq = sequence_value(batch.get(peer)) if isinstance(batch, Mapping) else 0
        if single == peer:
            seq = max(seq, sequence_value(request.get("read_sequence")))
        if seq:
            marks[peer] = seq
    return marks


def metadata_time(value: Any) -> datetime | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        numeric = float(raw)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except (TypeError, ValueError, OverflowError):
            return None
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
    if abs(numeric) >= 10**12:
        numeric /= 1000
    try:
        return datetime.fromtimestamp(numeric, tz=UTC)
    except (OSError, OverflowError, ValueError):
        return None


def sequence_value(value: Any) -> int:
    raw = str(value or "").strip()
    return int(raw) if raw.isascii() and raw.isdecimal() and len(raw) <= 20 else 0


def _preview_text(message: Any) -> str:
    body = str(getattr(message, "body", "") or "").strip()
    if body:
        return body[:500]
    return {
        "image": "图片", "audio": "语音", "video": "视频", "file": "文件",
        "location": "位置", "face": "表情", "custom": "消息",
    }.get(str(getattr(message, "message_type", "") or "").lower(), "消息")


def visible_preview_metadata(metadata: Mapping[str, Any], now: datetime) -> dict[str, Any]:
    data = dict(metadata)
    if data.get("preview_expires_at"):
        deadline = metadata_time(data["preview_expires_at"])
        if deadline is None or deadline <= now:
            for key in list(data):
                if key.startswith("preview_") or key in {"last_message", "content", "last_message_id"}:
                    data.pop(key)
    if data.get("preview_revoked") is True:
        data.pop("content", None)
        data["last_message"] = "消息已撤回"
    return data


def archived_preview(
    metadata: Mapping[str, Any], last_at: datetime | None, message: Any
) -> dict[str, Any]:
    """Select a whole revision. Missing fields must not come from another row."""
    now = datetime.now(UTC)
    if message is not None and expired(message, now):
        message = None
    metadata = visible_preview_metadata(metadata, now)
    if metadata.get("preview_origin") == "message" and message is None:
        # A deleted/expired local projection cannot be recovered from an
        # auxiliary preview, even if a legacy deadline was wrong.
        metadata = {}
    if last_at and last_at.tzinfo is None:
        last_at = last_at.replace(tzinfo=UTC)
    occurred_at = getattr(message, "occurred_at", None)
    if occurred_at and occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=UTC)
    extra = getattr(message, "extra_data", None)
    extra = extra if isinstance(extra, Mapping) else {}
    mid = str(getattr(message, "upstream_message_id", "") or "")
    msg_seq = sequence_value(extra.get("message_sequence"))
    msg_provider = str(extra.get("message_provider") or "")
    msg_revoked = (
        str(getattr(message, "status", "") or "").lower() == "revoked"
        or str(extra.get("revoked") or "").lower() in {"1", "true"}
    )
    summary_text = str(metadata.get("last_message") or "")[:500]
    summary_at = metadata_time(metadata.get("preview_timestamp")) or last_at
    summary_seq = sequence_value(metadata.get("preview_sequence"))
    summary_id = str(metadata.get("preview_message_id") or metadata.get("message_id") or "")
    summary_provider = str(metadata.get("preview_provider") or "")
    # The TIM storage table contains both JD and legacy messages. Compare
    # sequence numbers only in the same namespace. Preserve the old one-second
    # precision tolerance for legacy timestamps with no usable sequence.
    comparable = not msg_provider or not summary_provider or msg_provider == summary_provider
    direction = metadata.get("preview_direction")
    # Legacy TIM summaries use the original wire ID, whereas the stored
    # row can use a derived key. Its exact aliases survive redaction.
    same = comparable and (not direction or direction == getattr(message, "direction", "")) and (
        bool(mid and mid == summary_id)
        or bool(summary_id and msg_provider == "tim" and summary_id in wire_ids(extra))
        or bool(msg_seq and msg_seq == summary_seq and not (mid and summary_id))
    )
    use_summary = message is None
    if message is not None and summary_text and not same:
        if comparable and summary_seq and msg_seq and summary_seq != msg_seq:
            use_summary = summary_seq > msg_seq
        elif summary_at and occurred_at:
            use_summary = summary_at > occurred_at + timedelta(seconds=1)
    if use_summary:
        text = summary_text
        timestamp = summary_at
        sequence = summary_seq
        message_id = summary_id
        provider = summary_provider
        revoked = metadata.get("preview_revoked") is True
        authoritative = metadata.get("preview_authoritative") is True
        inferred = metadata.get("preview_timestamp_inferred") is True
    else:
        text = _preview_text(message)
        timestamp = occurred_at
        sequence = msg_seq or (summary_seq if same else 0)
        message_id = mid
        provider = msg_provider or (summary_provider if same else "")
        revoked = msg_revoked or (same and metadata.get("preview_revoked") is True)
        authoritative = True
        inferred = False
    if revoked:
        text = "消息已撤回"
        if provider == "tim" and sequence and message_id == sequence_marker(str(sequence)):
            message_id = str(sequence)
    return {
        "last_message": text,
        "content": text,
        "preview_timestamp": timestamp.isoformat() if timestamp else "",
        "preview_sequence": str(sequence) if sequence else "",
        "preview_message_id": message_id,
        "preview_provider": provider,
        "preview_source": "archive",
        "preview_authoritative": authoritative,
        "preview_timestamp_inferred": inferred,
        "preview_revoked": revoked,
    }


def epoch_seconds(value: Any) -> float:
    raw = str(value or "").strip()
    try:
        parsed = float(raw)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if not math.isfinite(parsed):
        return 0.0
    absolute = abs(parsed)
    if absolute >= 10**15:
        parsed /= 1_000_000
    elif absolute >= 10**12:
        parsed /= 1_000
    return parsed


def conversation_time(value: Any) -> float:
    numeric = epoch_seconds(value)
    if numeric:
        return numeric
    raw = str(value or "").strip()
    if not raw:
        return 0.0
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return 0.0


def provider_sequence(value: Any) -> int:
    """Normalize stored/provider positions; requests use the stricter sequence_value."""
    raw = str(value or "").strip()
    try:
        return max(0, int(raw))
    except (TypeError, ValueError, OverflowError):
        return 0


def _is_jd(item: Mapping[str, Any]) -> bool:
    return (
        str(item.get("source") or "").strip().lower() == "jd_chat"
        or str(item.get("provider") or "").strip().lower() == "jd-chat"
    )


def attach_cached_summaries(
    items: list[dict[str, Any]],
    summaries: Mapping[str, Mapping[str, Any]],
) -> None:
    for item in items:
        peer = str(item.get("peer_id") or item.get("conversation_user") or "").strip()
        is_jd_item = _is_jd(item)
        cached = summaries.get(peer) if peer else None
        if isinstance(cached, Mapping):
            cached_preview = str(cached.get("last_message") or cached.get("content") or "")
            current_preview = str(item.get("last_message") or item.get("content") or "")
            cached_time = conversation_time(cached.get("preview_timestamp"))
            current_time = conversation_time(item.get("preview_timestamp"))
            cached_sequence = provider_sequence(cached.get("preview_sequence"))
            current_sequence = provider_sequence(item.get("preview_sequence"))
            cached_id = str(cached.get("preview_message_id") or "")
            current_id = str(item.get("message_id") or "")
            same_message = bool(current_id and current_id == cached_id)
            if is_jd_item:
                # The shared archive also holds TIM mirrors. A large TIM
                # sequence is not a later JD message. Keep the provider row
                # intact: verified newer events arrive on the live/archived
                # paths with their own identity and must not inherit this
                # row's unread counter or sender.
                use_cached = (
                    not item.get("preview_revoked")
                    and same_message
                    and (not current_preview or cached.get("preview_revoked") is True)
                )
            else:
                use_cached = not current_preview or (cached_time, cached_sequence) >= (
                    current_time, current_sequence
                )
            if cached_preview and use_cached:
                item["last_message"] = cached_preview
                item["content"] = cached_preview
                if not is_jd_item:
                    item["preview_timestamp"] = cached.get("preview_timestamp") or ""
                    item["preview_sequence"] = cached.get("preview_sequence") or ""
                item["preview_message_id"] = cached_id
                item["preview_revoked"] = cached.get("preview_revoked") is True
                item["preview_source"] = cached.get("preview_source") or "archive"
                item["preview_authoritative"] = cached.get("preview_authoritative") is True
                item["preview_timestamp_inferred"] = (
                    cached.get("preview_timestamp_inferred") is True
                )
            cached_read_seq = provider_sequence(
                cached.get("read_through_sequence")
            )
            if cached_read_seq > 0:
                existing_read_seq = provider_sequence(
                    item.get("read_through_sequence")
                )
                effective_read_seq = max(existing_read_seq, cached_read_seq)
                item["read_through_sequence"] = str(effective_read_seq)
                item_seq = provider_sequence(
                    item.get("activity_sequence") or item.get("MsgSeq")
                )
                if is_jd_item and item_seq > 0 and item_seq <= effective_read_seq:
                    item["unread_count"] = 0
            cached_read_through = str(cached.get("read_through_at") or "").strip()
            if cached_read_through:
                item["read_through_at"] = cached_read_through
                if not (is_jd_item and item.get("unread_authoritative") is True):
                    read_through_time = conversation_time(cached_read_through)
                    summary_activity = conversation_time(item.get("timestamp"))
                    if read_through_time > 0 and (
                        not summary_activity or summary_activity <= read_through_time
                    ):
                        item["unread_count"] = 0
        activity_time = conversation_time(item.get("timestamp"))
        preview_time = conversation_time(item.get("preview_timestamp"))
        activity_sequence = provider_sequence(
            item.get("activity_sequence") or item.get("MsgSeq")
        )
        preview_sequence = provider_sequence(item.get("preview_sequence"))
        if (
            is_jd_item
            and item.get("preview_authoritative") is True
            and bool(item.get("last_message") or item.get("content"))
            and (not activity_sequence or preview_sequence >= activity_sequence)
        ):
            item["preview_stale"] = False
        else:
            item["preview_stale"] = bool(
                activity_time
                and (
                    not preview_time
                    or activity_time > preview_time
                    or (
                        activity_time == preview_time
                        and (
                            (activity_sequence and activity_sequence > preview_sequence)
                            or item.get("preview_authoritative") is not True
                            or item.get("preview_timestamp_inferred") is True
                        )
                    )
                )
            )


def apply_read_watermarks(
    items: list[dict[str, Any]],
    watermarks: Mapping[str, Any],
    sequence_watermarks: Mapping[str, Any] | None = None,
) -> bool:
    changed = False
    seq_map = sequence_watermarks if isinstance(sequence_watermarks, Mapping) else {}
    for item in items:
        if not isinstance(item, dict):
            continue
        peer = str(item.get("peer_id") or item.get("conversation_user") or "").strip()
        if not peer:
            continue
        is_jd_item = _is_jd(item)
        raw_seq_watermark = seq_map.get(peer)
        seq_watermark = provider_sequence(raw_seq_watermark)
        if seq_watermark > 0:
            existing_read_seq = provider_sequence(
                item.get("read_through_sequence")
            )
            effective_seq = max(existing_read_seq, seq_watermark)
            effective_seq_str = str(effective_seq)
            if item.get("read_through_sequence") != effective_seq_str:
                item["read_through_sequence"] = effective_seq_str
                changed = True
            item_seq = provider_sequence(
                item.get("activity_sequence") or item.get("MsgSeq")
            )
            if is_jd_item and item_seq > 0 and item_seq <= effective_seq:
                if int(item.get("unread_count") or 0) != 0:
                    item["unread_count"] = 0
                    changed = True
        raw_watermark = str(watermarks.get(peer) or "").strip() if isinstance(watermarks, Mapping) else ""
        if not raw_watermark:
            continue
        watermark_time = conversation_time(raw_watermark)
        if watermark_time <= 0:
            continue
        activity_time = conversation_time(item.get("timestamp"))
        if item.get("read_through_at") != raw_watermark:
            item["read_through_at"] = raw_watermark
            changed = True
        is_jd_authoritative = is_jd_item and item.get("unread_authoritative") is True
        if not is_jd_authoritative and (not activity_time or activity_time <= watermark_time):
            if int(item.get("unread_count") or 0) != 0:
                item["unread_count"] = 0
                changed = True
    return changed


def merge_dismissed_watermarks(
    left: Mapping[str, Any] | None,
    right: Mapping[str, Any] | None,
) -> dict[str, Any]:
    l_map = left if isinstance(left, Mapping) else {}
    r_map = right if isinstance(right, Mapping) else {}
    l_seq = provider_sequence(
        l_map.get("sequence") or l_map.get("dismissed_through_sequence")
    )
    r_seq = provider_sequence(
        r_map.get("sequence") or r_map.get("dismissed_through_sequence")
    )
    l_ts_raw = l_map.get("timestamp") or l_map.get("dismissed_through_at")
    r_ts_raw = r_map.get("timestamp") or r_map.get("dismissed_through_at")
    l_ts = conversation_time(l_ts_raw)
    r_ts = conversation_time(r_ts_raw)
    l_mid = str(l_map.get("message_id") or l_map.get("dismissed_message_id") or "").strip()[:256]
    r_mid = str(r_map.get("message_id") or r_map.get("dismissed_message_id") or "").strip()[:256]
    best_ts_raw = r_ts_raw if r_ts >= l_ts and r_ts > 0 else (l_ts_raw if l_ts > 0 else "")
    best_mid = r_mid if (r_seq >= l_seq and r_mid) else (l_mid or r_mid)
    return {
        "timestamp": best_ts_raw if best_ts_raw is not None else "",
        "sequence": max(l_seq, r_seq),
        "message_id": best_mid,
    }


def is_conversation_dismissed(
    item: Mapping[str, Any],
    watermark: Mapping[str, Any] | None,
) -> bool:
    if not isinstance(item, Mapping) or not isinstance(watermark, Mapping):
        return False
    d_seq = provider_sequence(
        watermark.get("sequence") or watermark.get("dismissed_through_sequence")
    )
    d_time = conversation_time(
        watermark.get("timestamp") or watermark.get("dismissed_through_at")
    )
    d_mid = str(
        watermark.get("message_id") or watermark.get("dismissed_message_id") or ""
    ).strip()
    if d_seq <= 0 and d_time <= 0 and not d_mid:
        return False
    i_mid = str(
        item.get("message_id")
        or item.get("msg_uid")
        or item.get("msg_key")
        or ""
    ).strip()
    if d_mid and i_mid and d_mid == i_mid:
        return True
    i_seq = provider_sequence(
        item.get("activity_sequence")
        or item.get("preview_sequence")
        or item.get("MsgSeq")
    )
    if i_seq > 0 and d_seq > 0:
        return i_seq <= d_seq
    i_time = conversation_time(
        item.get("timestamp") or item.get("preview_timestamp")
    )
    if i_time > 0 and d_time > 0:
        if abs(d_time - round(d_time)) < 1e-6:
            limit_time = math.floor(d_time) + 0.999999
        else:
            limit_time = d_time + 0.001
        return i_time <= limit_time
    if i_time <= 0 and i_seq <= 0:
        return True
    return False


def filter_dismissed_conversations(
    items: list[dict[str, Any]],
    dismissed_watermarks: Mapping[str, Any] | None,
) -> tuple[list[dict[str, Any]], bool]:
    if not isinstance(dismissed_watermarks, Mapping) or not dismissed_watermarks:
        return items, False
    filtered: list[dict[str, Any]] = []
    changed = False
    for item in items:
        if not isinstance(item, dict):
            continue
        peer = str(item.get("peer_id") or item.get("conversation_user") or "").strip()
        wm = dismissed_watermarks.get(peer) if peer else None
        if peer and isinstance(wm, Mapping) and is_conversation_dismissed(item, wm):
            changed = True
            continue
        filtered.append(item)
    return filtered, changed
