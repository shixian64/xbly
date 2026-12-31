"""Normalize JD read payloads for HTTP, live delivery and history reconciliation.

This module is deliberately independent of the HTTP handler and native adapter.
The caller owns authorization, provider calls and persistence.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, datetime
from typing import Any, Mapping, NamedTuple
from urllib.parse import urlparse

from bbw_web.conversation_state import SYSTEM_CUSTOMER_SERVICE_UID, conversation_time, epoch_seconds, provider_sequence
from bbw_web.message_quote import normalize_message_quote


def first(mapping: Mapping[str, Any], keys: tuple[str, ...], default: Any = "") -> Any:
    """Read the first present (including camel/snake case) JD field."""
    for key in keys:
        if key in mapping:
            value = mapping.get(key)
            if value is not None and value != "":
                return value
    return default


def uid(value: Any) -> str:
    """Normalize a JD numeric user id without introducing ``.0`` suffixes."""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    raw = str(value).strip()
    if raw.endswith(".0") and raw[:-2].isdigit():
        raw = raw[:-2]
    return raw


def participants(row: Mapping[str, Any]) -> tuple[str, str]:
    return (
        uid(first(row, ("fromUserId", "from_user_id", "senderId", "sender_id", "from"))),
        uid(first(row, ("toUserId", "to_user_id", "receiverId", "receiver_id", "to"))),
    )


def conversation_pair(
    row: Mapping[str, Any], account: str, *, require_exact_pair: bool = False,
    summary: bool = False,
) -> tuple[str, str, str] | None:
    """Resolve sender, receiver and peer before trusting an ID or a preview."""
    sender, receiver = participants(row)
    if not account:
        return None
    if sender and receiver:
        if account not in (sender, receiver):
            return None
        peer = receiver if sender == account else sender
    elif require_exact_pair:
        return None
    else:
        # A legacy proxy may omit one participant. A partner hint must
        # never override another explicit participant, even on a duplicate.
        keys = ("partnerId", "partner_id", "peerId", "peer_id")
        if summary:
            keys += ("conversationUser",)
        peer = uid(first(row, keys))
        if (sender or receiver) not in ("", account, peer):
            return None
    if not peer or peer == account:
        return None
    return sender, receiver, peer


def is_recalled(message_type: Any, status: str) -> bool:
    return (
        status.strip().upper() in {"RECALLED", "USER_RECALLED"}
        or str(message_type or "").strip().lower() in {"recall_message", "recalled", "user_recalled"}
    )



def number(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(str(value).strip()))
    except (TypeError, ValueError, OverflowError):
        return default


def message_text(value: Any) -> str:
    """Extract display text from a JD TEXT/rich content value."""
    if isinstance(value, Mapping):
        for key in ("text", "content", "body", "message", "description", "title"):
            if key in value and value.get(key) not in (None, ""):
                return message_text(value.get(key))
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(
            part for part in (message_text(item) for item in value) if part
        ).strip()
    return str(value or "").strip()


# Some proxies wrap the native list in nested collection envelopes.
COLLECTION_KEYS = (
    "data",
    "items",
    "list",
    "records",
    "messages",
    "conversations",
    "content",
    "results",
)
_MESSAGE_ID_KEYS = ("messageId", "message_id", "msgUID", "msg_uid", "id", "messageKey", "message_key")
ROW_KEYS = frozenset(
    {
        *(key for key in _MESSAGE_ID_KEYS if key != "id"),
        "fromUserId",
        "from_user_id",
        "toUserId",
        "to_user_id",
        "senderId",
        "sender_id",
        "receiverId",
        "receiver_id",
        "sequence",
        "timestamp",
        "unreadCount",
    }
)


_PAGE_META = frozenset({
    "timestamp", "code", "success", "ok", "message", "msg",
    "page", "size", "total", "hasMore", "has_more", "nextCursor", "next_cursor",
})


def timestamped_page(value: Mapping[str, Any]) -> bool:
    """A page timestamp is not a message clock. Never unwrap a row or its content."""
    if "timestamp" not in value:
        return False
    for _ in range(8):
        if str(value.get("code", "")) not in ("", "0", "200"):
            return False
        if value.get("ok", True) is not True or value.get("success", True) is not True:
            return False
        keys = value.keys() - _PAGE_META
        if len(keys) != 1:
            return False
        key = next(iter(keys))
        if key not in COLLECTION_KEYS or key == "content":
            return False
        child = value[key]
        if not isinstance(child, Mapping):
            return isinstance(child, (list, tuple))
        value = child
    return False


_HISTORY_ROW_KEYS = ROW_KEYS | {"id", "from", "to"}


def verified_collection_size(value: Any, *, require_complete: bool = False) -> int | None:
    """Count original entries in one unambiguous page, before row filtering."""
    for _ in range(9):
        if isinstance(value, (list, tuple)):
            return len(value)
        if not isinstance(value, Mapping):
            return None
        if str(value.get("code", "")) not in ("", "0", "200"):
            return None
        if value.get("ok", True) is not True or value.get("success", True) is not True:
            return None
        if not _HISTORY_ROW_KEYS.isdisjoint(value) and not timestamped_page(value):
            return None
        if require_complete and any(
            str(value.get(key) or "").strip().lower() not in {"", "0", "false"}
            for key in ("hasMore", "has_more", "nextCursor", "next_cursor")
        ):
            return None
        # Neither a row with empty content nor competing collections establish
        # a complete read of this particular conversation.
        keys = [key for key in COLLECTION_KEYS if key in value]
        if len(keys) != 1:
            return None
        value = value[keys[0]]
    return None


_EARLIEST_NOTICE = datetime(2000, 1, 1, tzinfo=UTC).timestamp()


def notice_page_kind(payload: Any, account: str, now: datetime, *, peer: str = "") -> str:
    """Recognize the entire original notice page, never a filtered projection.

    A strictly mixed page is still rejected, never credited as private history
    or as a pure system page. The distinction only scopes its retry hold.
    """
    if not isinstance(payload, list) or not payload:
        return ""
    native = other = False
    ids = set()
    for row in payload:
        if not isinstance(row, Mapping) or row.get("type") not in ("SYSTEM", "OFFENSE_REVIEW"):
            return ""
        if row.keys() & {
            "senderId", "sender_id", "from_user_id", "from", "receiverId", "receiver_id",
            "to_user_id", "to", "partnerId", "partner_id", "peerId", "peer_id",
        }:
            return ""
        if str(row.get("toUserId")) != account:
            return ""
        sender = str(row.get("fromUserId"))
        if re.fullmatch(r"0|-[1-9][0-9]{0,18}", sender):
            native = True
        elif (peer and sender not in {account, peer, SYSTEM_CUSTOMER_SERVICE_UID}
              and re.fullmatch(r"[1-9][0-9]{0,18}", sender)):
            other = True
        else:
            return ""
        if not isinstance(row.get("messageId"), str) or not row["messageId"].strip():
            return ""
        ids.add(row["messageId"].strip())
        if not _EARLIEST_NOTICE <= epoch_seconds(row.get("timestamp")) <= now.timestamp() + 60:
            return ""
    if not native:
        return ""
    if other:
        return "mixed" if len(ids) == len(payload) else ""
    return "native"


# v162 ChatRepository.loadMoreMessages asks for PAGE_SIZE + 1, takes 20
# and uses the 21st original row as the continuation flag.
NATIVE_HISTORY_LOOKAHEAD = 21


def verified_export_tail(result: Any, account: str, peer: str, items: list[dict[str, Any]]) -> bool:
    """Certify only a short native window. The browser must also match its overlap."""
    payload = result_data(result)
    if not isinstance(payload, list) or not 0 < len(payload) < NATIVE_HISTORY_LOOKAHEAD or not items:
        return False
    # A projection shortened by a foreign message, broken DTO, or duplicate
    # is NOT evidence of the end. Native notices addressed to this account
    # may share a page; they are never exported and cannot prove an end alone.
    ids: set[str] = set()
    notices = []
    for row in payload:
        if not isinstance(row, Mapping):
            return False
        pair = conversation_pair(row, account, require_exact_pair=True)
        if not pair or pair[2] != peer:
            notices.append(row)
            continue
        key = message_id(row)
        if not key or key in ids:
            return False
        ids.add(key)
    if notices and not notice_page_kind(notices, account, datetime.now(UTC), peer=peer):
        return False
    return ids == {item["id"] for item in items}


def verified_empty_history_page(value: Any) -> bool:
    """Filtering every row or receiving HTTP 200 alone is not evidence of an empty history."""
    return verified_collection_size(value) == 0


def _is_row(value: Mapping[str, Any]) -> bool:
    if timestamped_page(value):
        return False
    # An envelope can also have its own "id". Only accept the short spelling
    # as a message identity alongside a participant field.
    return not ROW_KEYS.isdisjoint(value) or ("id" in value and ("from" in value or "to" in value))


def collection_rows(payload: Any) -> list[dict[str, Any]]:
    """Extract JD message/conversation rows without importing protocol-core."""

    # Track only the current recursion path. A page-wide set of object IDs
    # loses legitimate siblings when temporary decoded wrappers are reused.
    active: set[int] = set()

    def walk(value: Any, depth: int = 0) -> list[dict[str, Any]]:
        if value is None or depth > 8:
            return []
        if isinstance(value, str):
            raw = value.strip()
            if raw[:1] in {"[", "{"}:
                try:
                    return walk(json.loads(raw), depth + 1)
                except (TypeError, ValueError, RecursionError):
                    return []
            return []
        if not isinstance(value, (Mapping, list, tuple)):
            return []
        marker = id(value)
        if marker in active:
            return []
        active.add(marker)
        try:
            if isinstance(value, (list, tuple)):
                rows: list[dict[str, Any]] = []
                for item in value:
                    if isinstance(item, Mapping) and _is_row(item):
                        rows.append(dict(item))
                    else:
                        rows.extend(walk(item, depth + 1))
                return rows
            if _is_row(value):
                return [dict(value)]
            for key in COLLECTION_KEYS:
                if key not in value:
                    continue
                child = value[key]
                if isinstance(child, (list, tuple)) and not child:
                    return []
                rows = walk(child, depth + 1)
                if rows or child in (None, "", {}):
                    return rows
            return []
        finally:
            active.remove(marker)

    return walk(payload)


def result_dict(result: Any) -> dict[str, Any]:
    """Convert a JD result without requiring the concrete adapter class."""
    if isinstance(result, Mapping):
        return dict(result)
    converter = getattr(result, "to_dict", None)
    if callable(converter):
        try:
            converted = converter()
            if isinstance(converted, Mapping):
                payload = dict(converted)
                # Older wrappers can omit the direct write/receipt markers.
                for key in ("ws_sent", "delivery_uncertain", "delivery_rejected"):
                    if getattr(result, key, None) is True:
                        payload[key] = True
                return payload
        except Exception:
            pass
    output: dict[str, Any] = {}
    for key in (
        "ok", "success", "status", "status_code", "error", "error_info", "data",
        "ws_sent", "delivery_uncertain", "delivery_rejected", "delivery",
    ):
        if hasattr(result, key):
            output[key] = getattr(result, key)
    return output


def result_data(result: Any) -> Any:
    if isinstance(result, (list, tuple)):
        return result
    if isinstance(result, Mapping):
        return result.get("data", result)
    return getattr(result, "data", None)


def result_ok(result: Any) -> bool:
    """Read success from a real result or a lightweight injected response.

    Production ``JdChatResult`` always carries ``ok``.  Tests and a few older
    wrappers return a bare list or ``{"data": [...]}``, neither of which has
    an explicit success flag; those shapes are successful unless an explicit
    error/status says otherwise.
    """
    if isinstance(result, (list, tuple)):
        return True
    if isinstance(result, Mapping):
        for key in ("ok", "success"):
            if key in result and result.get(key) is not None:
                return bool(result.get(key))
        for key in ("error", "error_info", "errorInfo", "message"):
            value = result.get(key)
            if value not in (None, "", False):
                # A normal response may include a human-readable message;
                # only classify it as failure when an explicit error field is
                # populated or status/code is non-success below.
                if key != "message" or result.get("status") in ("error", "failed", "fail"):
                    return False
        status = result.get("status_code", result.get("status"))
        if isinstance(status, str) and status.strip().lower() in {"error", "failed", "fail"}:
            return False
        try:
            if status is not None and not (200 <= int(status) < 300):
                return False
        except (TypeError, ValueError, OverflowError):
            pass
        code = result.get("code")
        try:
            if code is not None and int(code) >= 400:
                return False
        except (TypeError, ValueError, OverflowError):
            pass
        # Presence of a data/collection member is enough for envelope-shaped
        # fake clients, including an authoritative empty list.
        return any(key in result for key in ("data", "items", "list", "messages", "conversations"))
    for key in ("ok", "success"):
        value = getattr(result, key, None)
        if value is not None:
            return bool(value)
    return False


class MessageFormat(NamedTuple):
    kind: str
    object_name: str
    preview: str = ""


_FORMATS = {
    alias: spec
    for aliases, spec in (
        (("text", "txt", "1"), MessageFormat("text", "TIMTextElem")),
        (("image", "picture", "3"), MessageFormat("image", "TIMImageElem", "[图片]")),
        (("audio", "voice", "sound", "4"), MessageFormat("audio", "TIMSoundElem", "[语音]")),
        (("video", "5"), MessageFormat("video", "TIMVideoFileElem", "[视频]")),
        (("file", "6"), MessageFormat("file", "TIMFileElem", "[文件]")),
        (("sticker", "emoji"), MessageFormat("sticker", "TIMFaceElem", "[表情]")),
        (("location",), MessageFormat("location", "TIMLocationElem", "[位置]")),
    )
    for alias in aliases
}


def message_format(message_type: Any) -> MessageFormat:
    raw = str(message_type or "").strip()
    if raw.lower() == "link":
        return MessageFormat("link", raw, "[链接]")
    return _FORMATS.get(raw.lower()) or MessageFormat("text", raw or "TIMTextElem")


def message_id(row: Mapping[str, Any]) -> str:
    return uid(first(row, _MESSAGE_ID_KEYS))


def pending_send_matches(
    make_id: Callable[[str, str, str], str] | None,
    sender: str, peer: str, items: Iterable[dict[str, Any]], header: str,
) -> Iterator[tuple[dict[str, Any], str]]:
    """Match local sends only to exact, already authorized outgoing rows."""
    if not header or len(header) > 1536 or not sender or not peer or not callable(make_id):
        return
    # No lookups or provider calls. Text and timestamps are never evidence.
    pending = {
        make_id(sender, peer, key): key
        for key in header.split(",", 16)[:16]
        if re.fullmatch(r"local-(?:text|image|audio|video|file|face|flash)-[a-zA-Z0-9-]{1,72}", key)
    }
    for item in items:
        if (
            item["id"] in pending
            and item.get("direction", item.get("flow")) == "out"
            and item.get("from") == sender and item.get("to") == peer
        ):
            yield item, pending[item["id"]]


def message_timestamp(row: Mapping[str, Any]) -> Any:
    return first(row, (
        "timestamp", "msgTimestamp", "msg_timestamp", "sentAt", "sent_at", "createdAt", "created_at", "time",
    ), 0)


def message_sequence(row: Mapping[str, Any]) -> str:
    # The list, history and replay endpoints use different spellings for
    # the same position. Never substitute the message id or a client clock.
    for key in (
        "sequence", "activitySequence", "activity_sequence", "msgSequence",
        "msg_sequence", "MsgSeq", "msgSeq", "msg_seq", "seq",
    ):
        value = provider_sequence(row.get(key))
        if value:
            return str(value)
    return ""


def message_order(item: Mapping[str, Any]) -> tuple[int, float]:
    """History breaks ties by stable ID; live batches use provider order."""
    seq = provider_sequence(
        item.get("sequence") or item.get("msg_sequence") or item.get("MsgSeq")
    )
    return seq, conversation_time(item.get("timestamp") or item.get("time"))


def safe_http_url(value: Any) -> str:
    text = str(value or "").strip()
    if not text or len(text) > 4096 or any(ord(ch) < 32 for ch in text):
        return ""
    try:
        parsed = urlparse(text)
    except ValueError:
        return ""
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        return ""
    if parsed.username or parsed.password:
        return ""
    return text


def _extract_media(raw: Mapping[str, Any], kind: str) -> dict[str, Any] | None:
    if kind not in {"image", "audio", "video", "file"}:
        return None
    sources: list[Mapping[str, Any]] = []
    raw_attachments = raw.get("attachments")
    if isinstance(raw_attachments, str) and raw_attachments.strip().startswith("["):
        try:
            raw_attachments = json.loads(raw_attachments)
        except Exception:
            raw_attachments = None
    if isinstance(raw_attachments, (list, tuple)):
        for entry in raw_attachments[:8]:
            if isinstance(entry, Mapping):
                sources.append(entry)
    raw_media = raw.get("media")
    if isinstance(raw_media, Mapping):
        sources.append(raw_media)
    raw_payload = raw.get("payload")
    if isinstance(raw_payload, Mapping):
        sources.append(raw_payload)
    sources.append(raw)

    def first_url(keys: tuple[str, ...]) -> str:
        for src in sources:
            candidate = safe_http_url(first(src, keys, ""))
            if candidate:
                return candidate
        return ""

    def first_str(keys: tuple[str, ...], limit: int = 255) -> str:
        for src in sources:
            val = str(first(src, keys, "") or "").strip()
            if val:
                return val[:limit]
        return ""

    def first_int(keys: tuple[str, ...]) -> int:
        for src in sources:
            val = number(first(src, keys, 0), 0)
            if val > 0:
                return val
        return 0

    if kind == "video":
        url = first_url(("videoUrl", "video_url", "url", "fileUrl", "file_url"))
    elif kind == "image":
        url = first_url(("originalUrl", "original_url", "imageUrl", "image_url", "url", "fileUrl", "file_url"))
    else:
        url = first_url(("audioUrl", "audio_url", "fileUrl", "file_url", "url"))
    thumbnail = first_url(("thumbnailUrl", "thumbnail_url", "thumbUrl", "thumb_url", "snapshotUrl", "snapshot_url", "thumbnail"))
    if not url and not thumbnail:
        return None
    primary_url = url or thumbnail
    thumb_url = thumbnail or (primary_url if kind == "image" else "")
    width = first_int(("width", "imageWidth", "image_width", "snapshotWidth", "snapshot_width"))
    height = first_int(("height", "imageHeight", "image_height", "snapshotHeight", "snapshot_height"))
    size = first_int(("size", "fileSize", "file_size", "imageSize", "image_size", "videoSize", "video_size"))
    duration = first_int(("duration", "second", "audioSecond", "audio_second", "videoSecond", "video_second"))
    mime_type = first_str(("mimeType", "mime_type", "contentType", "content_type", "mime"), 160)
    file_name = first_str(("fileName", "file_name", "filename", "name"), 255)
    attachment_id = first_str(("id", "attachmentId", "attachment_id"), 128)
    media: dict[str, Any] = {
        "url": primary_url,
        "thumbnail": thumb_url,
        "thumbnail_url": thumb_url,
        "width": width,
        "height": height,
        "size": size,
        "duration": duration,
        "mime": mime_type,
        "content_type": mime_type,
        "name": file_name,
        "file_name": file_name,
    }
    if kind == "image":
        media["original_url"] = primary_url
        media["image_url"] = primary_url
    elif kind == "video":
        media["video_url"] = primary_url
    if attachment_id:
        media["jd_attachment_id"] = attachment_id
    return media


def _outgoing_peer_read(
    raw: Mapping[str, Any], direction: str, raw_status: str
) -> bool | None:
    if direction != "out":
        return None
    for key in ("isPeerRead", "is_peer_read", "read", "isRead"):
        val = raw.get(key)
        if isinstance(val, bool):
            return val
    status_upper = str(raw_status or "").strip().upper()
    if status_upper == "READ":
        return True
    if status_upper in {"SENT", "DELIVERED", "UNREAD"}:
        return False
    return None


def _message_content(
    raw: Mapping[str, Any], spec: MessageFormat,
) -> tuple[str, str, dict[str, Any] | None]:
    text = message_text(first(raw, ("content", "text", "body", "message")))
    if spec.kind in {"image", "audio", "video", "file"}:
        return spec.kind, text, _extract_media(raw, spec.kind)
    if spec.kind == "sticker":
        media = _extract_media(raw, "image")
        if media is not None:
            return "image", text, media
    if spec.kind == "location" and not text:
        location = raw.get("location")
        if isinstance(location, Mapping):
            name = str(location.get("name") or location.get("title") or "").strip()
            address = str(location.get("address") or "").strip()
            label = " · ".join(part for part in (name, address) if part)
            if label:
                text = f"{spec.preview} {label}"
    return "text", text or spec.preview, None


def jd_message_quote(raw_quote: Any) -> dict[str, str]:
    if not isinstance(raw_quote, Mapping):
        return {}
    return normalize_message_quote(
        {
            "message_id": first(raw_quote, ("messageId", "message_id", "id"), ""),
            "sender_uid": uid(first(raw_quote, ("fromUserId", "from_user_id", "sender_uid"), "")),
            "sender_name": message_text(
                first(raw_quote, ("fromUserNickname", "sender_name", "senderName"), "")
            ),
            "text": message_text(first(raw_quote, ("content", "text", "preview"), "")),
            "kind": str(first(raw_quote, ("type", "kind"), "text") or "text").lower(),
            "thumbnail_url": safe_http_url(
                first(raw_quote, ("thumbnailUrl", "thumbnail_url"), "")
            ),
        }
    )


def _message_item(
    raw: Mapping[str, Any], account: str, peer: str, *, require_exact_pair: bool,
) -> dict[str, Any] | None:
    pair = conversation_pair(raw, account, require_exact_pair=require_exact_pair)
    if not pair or pair[2] != peer:
        return None
    sender, receiver, _ = pair
    mid = message_id(raw)
    if not mid:
        # A history row without a stable id cannot be safely reconciled
        # with optimistic/archive rows; skip it rather than showing a
        # duplicate on every refresh.
        return None
    timestamp = message_timestamp(raw)
    sequence_raw = message_sequence(raw)
    message_type = first(raw, ("type", "messageType", "message_type"), "TEXT")
    spec = message_format(message_type)
    direction = "out" if sender == account else "in" if sender else ""
    raw_status = str(first(raw, ("status", "messageStatus", "message_status"), "") or "")
    kind, text, media = _message_content(raw, spec)
    peer_read = _outgoing_peer_read(raw, direction, raw_status)
    read_at = str(
        first(raw, ("readAt", "read_at", "readTime", "read_time"), "") or ""
    ).strip()
    item: dict[str, Any] = {
        # ``canonical_message_id`` deliberately equals the JD id.  The
        # browser archive projection stores the same upstream id, so this
        # makes provider/archive reconciliation deterministic.
        "id": mid,
        "message_id": mid,
        "message_key": mid,
        "msg_key": mid,
        "msg_uid": mid,
        "canonical_message_id": mid,
        "sequence": str(sequence_raw or ""),
        "msg_sequence": str(sequence_raw or ""),
        "MsgSeq": str(sequence_raw or ""),
        "client_message_id": str(
            first(raw, ("clientMessageId", "client_message_id", "clientMessageKey"), "")
            or ""
        ),
        "from": sender,
        "to": receiver,
        "from_user_id": sender,
        "to_user_id": receiver,
        "from_account": sender,
        "to_account": receiver,
        "peer_id": peer,
        "peer": peer,
        "text": text,
        "content": text,
        "body": text,
        "timestamp": timestamp,
        "time": timestamp,
        # Keep native type in ``type`` for diagnostics while ``kind`` /
        # ``message_type`` provide the browser's normalized media kind.
        "type": str(message_type or "TEXT"),
        "kind": kind,
        "message_type": kind,
        "native_type": str(message_type or "TEXT"),
        "direction": direction,
        "flow": direction,
        "status": raw_status,
        "object_name": spec.object_name,
        "objectName": spec.object_name,
        "source": "jd_chat",
        "provider": "jd-chat",
        "raw_message_id": mid,
        "rawMessageId": mid,
        "unread_count": max(
            0,
            number(first(raw, ("unreadCount", "unread_count"), 0), 0),
        ),
    }
    quote = jd_message_quote(raw.get("quote"))
    if quote:
        item["quote"] = quote
    if is_recalled(message_type, raw_status):
        item["revoked"] = True
    if peer_read is not None:
        item["is_peer_read"] = peer_read
        item["isPeerRead"] = peer_read
        item["read_state"] = "read" if peer_read else "unread"
    if read_at:
        item["read_at"] = read_at
        item["read_time"] = read_at
    if media is not None:
        item["media"] = media
        item["payload"] = dict(media)
        item["url"] = media["url"]
        if media.get("thumbnail"):
            item["thumbnail_url"] = media["thumbnail"]
        if kind == "image":
            item["image_url"] = media["url"]
        elif kind == "video":
            item["video_url"] = media["url"]
        elif kind == "file":
            item["file_url"] = media["url"]
            if media.get("name"):
                item["file_name"] = media["name"]
    return item


_MEDIA_FIELDS = (
    "media", "payload", "url", "thumbnail_url", "image_url", "video_url", "file_url", "file_name",
)


def _merge_duplicate(previous: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    """A sparse receipt is an update to the message, not a second message."""
    merged = {**previous, **item}
    for key in (
        "text", "content", "body", "client_message_id", "sequence", "msg_sequence", "MsgSeq",
        "timestamp", "time", "status", "from", "from_user_id", "from_account",
        "to", "to_user_id", "to_account", "direction", "flow",
    ):
        if not item[key]:
            merged[key] = previous[key]
    if not item.get("media") and (
        previous.get("media") or (not item["text"] and item["object_name"] == "TIMTextElem")
    ):
        for key in ("type", "native_type", "kind", "message_type", "object_name", "objectName"):
            merged[key] = previous[key]
    if previous.get("is_peer_read") is True or item.get("is_peer_read") is True:
        merged["is_peer_read"] = merged["isPeerRead"] = True
        merged["read_state"] = "read"
        merged["status"] = "READ"
    return merged


def redact_recall(item: dict[str, Any]) -> None:
    # Apply after the last merge so stale bodies, quotes and attachment
    # aliases cannot reappear on either the live or history path.
    item["isRevoked"] = item["is_revoked"] = True
    item["status"] = "RECALLED"
    item["text"] = item["content"] = item["body"] = ""
    for key in ("quote", *_MEDIA_FIELDS):
        item.pop(key, None)


def message_envelope(
    result: Any, account_uid: str, peer_uid: str, *, require_exact_pair: bool = False,
    page_size: int = 0, probe_short_pages: bool = False,
) -> dict[str, Any]:
    """Normalize v162 JD Chat history rows to the Web message envelope.

    The endpoint returns ``List<ChatMessage>`` (not TIM's ``MsgBody`` shape),
    and some reverse proxies wrap the list in ``data``/``items``.  Preserve the
    provider's message id as the canonical identity and expose all fields the
    browser's TIM-compatible normalizer understands.
    """

    payload = result_data(result)
    rows = collection_rows(payload)
    account = uid(account_uid)
    peer = uid(peer_uid)
    items_by_id: dict[str, dict[str, Any]] = {}
    for raw in rows:
        item = _message_item(raw, account, peer, require_exact_pair=require_exact_pair)
        if item is None:
            continue
        mid = item["id"]
        previous = items_by_id.get(mid)
        items_by_id[mid] = item if previous is None else _merge_duplicate(previous, item)
    for item in items_by_id.values():
        if item.get("revoked"):
            redact_recall(item)
    items = sorted(items_by_id.values(), key=lambda item: (*message_order(item), item["id"]))
    # Pagination belongs to the provider page, not the deduplicated view.
    # A full page may shrink after duplicate IDs or non-pair rows are removed.
    more = first(payload, ("has_more", "hasMore"), None) if isinstance(payload, Mapping) else None
    # Bare JD lists may be capped below the requested limit. Only an explicit
    # export probes the next boundary until JD confirms the end; interactive
    # scrolling keeps its usual short-page heuristic.
    if probe_short_pages:
        has_more = more if isinstance(more, bool) else bool(items)
    else:
        has_more = bool(page_size and items and (more if isinstance(more, bool) else len(rows) >= page_size))
    return {
        "ok": True,
        "items": items,
        "list": items,
        "count": len(items),
        "entity": "message",
        "status": 200,
        "source": "jd_chat",
        "provider": "jd-chat",
        **({"history_verified": False} if not items and not verified_empty_history_page(payload) else {}),
        "has_more": has_more,
        "next_before": "",
    }


def stickers_envelope(result: Any) -> dict[str, Any] | None:
    if not result_ok(result):
        return None
    raw_data = result_data(result)
    rows: list[dict[str, Any]] = []
    if isinstance(raw_data, Mapping):
        inner = raw_data.get("data") or raw_data.get("items") or raw_data.get("list") or raw_data.get("stickers")
        if isinstance(inner, (list, tuple)):
            rows = [dict(r) for r in inner if isinstance(r, Mapping)]
    elif isinstance(raw_data, (list, tuple)):
        rows = [dict(r) for r in raw_data if isinstance(r, Mapping)]
    if not rows:
        rows = collection_rows(raw_data)
    if not rows:
        return None
    by_cat: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    flat_items: list[dict[str, Any]] = []
    for idx, row in enumerate(rows[:500]):
        img_url = safe_http_url(first(row, ("imageUrl", "image_url", "url", "stickerUrl"), ""))
        thumb_url = safe_http_url(first(row, ("thumbnailUrl", "thumbnail_url", "thumbnail"), "")) or img_url
        if not img_url and not thumb_url:
            continue
        primary = img_url or thumb_url
        sid = str(first(row, ("id", "stickerId", "sticker_id"), idx + 1) or (idx + 1)).strip()[:80]
        sname = message_text(first(row, ("name", "title", "unicode"), ""))[:80] or f"表情 {idx + 1}"
        cat = message_text(first(row, ("category", "groupName", "group_name"), ""))[:60] or "收藏表情"
        sort_order = number(first(row, ("sortOrder", "sort_order", "index"), idx), idx)
        entry = {
            "id": sid,
            "name": sname,
            "category": cat,
            "url": primary,
            "imageUrl": primary,
            "thumbnail": thumb_url or primary,
            "thumbnailUrl": thumb_url or primary,
            "data": primary,
            "sortOrder": sort_order,
        }
        by_cat.setdefault(cat, []).append((sort_order, entry))
        flat_items.append(entry)
    if not flat_items:
        return None
    groups: list[dict[str, Any]] = []
    for g_idx, (cat_name, entries) in enumerate(by_cat.items()):
        sorted_stickers = [item for _, item in sorted(entries, key=lambda pair: pair[0])]
        groups.append(
            {
                "id": f"jd-{g_idx + 1}",
                "group_id": g_idx + 1,
                "name": cat_name,
                "group_name": cat_name,
                "icon": sorted_stickers[0]["thumbnail"],
                "stickers": sorted_stickers,
            }
        )
    return {
        "ok": True,
        "provider": "jd-chat",
        "source": "jd_chat",
        "groups": groups,
        "items": flat_items,
        "list": flat_items,
        "count": len(flat_items),
    }
