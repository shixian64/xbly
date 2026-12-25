"""Shared conversation projections and read receipt boundaries."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Mapping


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


def archived_preview(
    metadata: Mapping[str, Any], last_at: datetime | None, message: Any
) -> dict[str, Any]:
    """Select a whole revision. Missing fields must not come from another row."""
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
    same = bool(mid and mid == summary_id) or bool(
        comparable and msg_seq and msg_seq == summary_seq and not (mid and summary_id)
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
