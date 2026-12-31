"""Banghua JD Chat HTTP adapter used by the Web BFF.

The v162 Android client authenticates this API with the account ``user_token``
as a Bearer token.  This is deliberately kept server-side; browser code never
receives the token.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import ssl
import threading
import time
import urllib.parse
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from ..telemetry import measure_upstream_call


JD_CHAT_BASE = "https://test.banghua.xin"
SEND_ACK_WAIT_SECONDS = 5.0


def _safe_jd_attachment_url(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not (0 < len(text) <= 2048) or any(ord(ch) < 32 for ch in text):
        return ""
    try:
        parsed = urllib.parse.urlsplit(text)
    except ValueError:
        return ""
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        return ""
    if parsed.username or parsed.password or "token=" in parsed.query.lower():
        return ""
    return text


# The Android Retrofit service returns a bare JSON list today.  Older test and
# staging deployments have wrapped the same list in one or more ``data`` /
# ``items`` / ``list`` objects, however.  Keep the expansion in the adapter so
# callers do not each grow subtly different response-shape heuristics.
_COLLECTION_KEYS = (
    "data",
    "items",
    "list",
    "records",
    "messages",
    "conversations",
    "content",
    "results",
)
_MESSAGE_KEYS = frozenset(
    {
        "messageId",
        "message_id",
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


def extract_collection_rows(payload: Any) -> list[dict[str, Any]]:
    """Return message/conversation rows from all known JD response shapes.

    ``ChatMessage`` itself is a mapping (it contains ``content``), so a mapping
    that already looks like one row must not be mistaken for an envelope.  The
    depth cap and ``seen`` set keep malformed recursive payloads harmless.
    Invalid scalar values are ignored rather than raising in a read path.
    """

    seen: set[int] = set()

    def walk(value: Any, depth: int = 0) -> list[dict[str, Any]]:
        if depth > 8 or value is None:
            return []
        if isinstance(value, str):
            raw = value.strip()
            if raw[:1] in {"[", "{"}:
                try:
                    return walk(json.loads(raw), depth + 1)
                except (TypeError, ValueError, json.JSONDecodeError):
                    return []
            return []
        if isinstance(value, (list, tuple)):
            rows: list[dict[str, Any]] = []
            for item in value:
                if isinstance(item, Mapping):
                    rows.append(dict(item))
                else:
                    rows.extend(walk(item, depth + 1))
            return rows
        if not isinstance(value, Mapping):
            return []
        marker = id(value)
        if marker in seen:
            return []
        seen.add(marker)
        mapping = dict(value)
        keys = {str(key) for key in mapping}
        if keys & _MESSAGE_KEYS:
            return [mapping]
        for key in _COLLECTION_KEYS:
            if key not in mapping:
                continue
            child = mapping.get(key)
            # An explicitly present empty list is an authoritative empty
            # collection; do not continue into unrelated envelope fields.
            if isinstance(child, (list, tuple)) and not child:
                return []
            rows = walk(child, depth + 1)
            if rows:
                return rows
            if child in (None, "", {}):
                return []
        return []

    return walk(payload)


def _ws_json_object(raw: Any) -> Optional[dict[str, Any]]:
    """Skip keepalives and malformed frames, but keep waiting for our own receipt."""
    if isinstance(raw, (str, bytes)):
        try:
            raw = json.loads(raw)
        except (ValueError, RecursionError):
            return None
    return raw if isinstance(raw, dict) else None


def _ack_decision(ack: Mapping[str, Any], *, websocket: bool = True) -> str:
    """Veto false confirmations; a correlated ACK or HTTP proof is still required."""
    yes = no = unclear = False
    # Only walk control envelopes, never the text/content of an HTTP message.
    stack = [(ack, 0)]
    while stack:
        part, depth = stack.pop()
        if depth > 5:
            return "pending"
        for key in ("type", "messageType", "message_type"):
            no |= str(part.get(key) or "").strip().upper() in {"ERROR", "NACK"}
        # An error diagnostic alone does not establish non-delivery.
        unclear |= part.get("error") not in (None, "", 0, "0", False)
        for key in ("delivery", "status", "code"):
            value = part.get(key)
            if value is None or value == "":
                continue
            state = str(value).strip().upper()
            if state in {"SENT", "CONFIRMED", "DELIVERED", "SUCCESS", "OK"}:
                yes = True
            elif state in {"ERROR", "FAILED", "FAIL", "REJECTED", "NACK"}:
                no = True
            elif state.isdecimal() and len(state) <= 3:
                number = int(state)
                if 400 <= number < 500 and number != 408:
                    no = True
                elif not (number == 0 or 200 <= number < 300 and number != 202):
                    unclear = True
            else:
                unclear = True
        for key in (
            "ok", "success", "delivery_rejected", "deliveryRejected", "delivery_uncertain", "deliveryUncertain",
            "delivery_not_sent", "deliveryNotSent", "ws_sent", "wsSent", "pending", "processing", "queued",
        ):
            if key not in part:
                continue
            flag = str(part[key]).strip().lower()
            if flag not in {"true", "1", "false", "0"}:
                unclear = True
            elif key in {"ok", "success"}:
                yes |= flag in {"true", "1"}
                no |= flag in {"false", "0"}
            elif key in {"delivery_rejected", "deliveryRejected"}:
                no |= flag in {"true", "1"}
            elif key in {"ws_sent", "wsSent"}:
                # Provider flags cannot establish a local pre-write failure.
                unclear |= flag in {"false", "0"}
            else:
                unclear |= flag in {"true", "1"}
        for key in ("data", "result", "payload", "ack", "content"):
            child = part.get(key)
            if isinstance(child, Mapping) and (websocket or key != "content"):
                stack.append((child, depth + 1))
    if unclear or (no and yes):
        return "pending"
    return "rejected" if no else "confirmed"


def _ack_frame(item: Mapping[str, Any]) -> tuple[str, Mapping[str, Any]]:
    """Find the frame for correlation, retaining the outer receipt for decisions."""
    for part in (item, item.get("data")):
        if isinstance(part, Mapping):
            kind = str(part.get("type") or part.get("messageType") or part.get("message_type") or "").upper()
            if kind in {"ACK", "ERROR", "NACK"}:
                return kind, part
    return "", item


def _ack_message_id(
    ack: Mapping[str, Any], expected_id: str, *, legacy_content: bool = True,
) -> str:
    """Resolve correlation without mistaking human-readable content for an ID."""
    content = ack.get("content")
    # APK-style ACKs put the original UUID in content; messageId can identify
    # the ACK frame itself. Preserve that proven match before newer aliases.
    if legacy_content and isinstance(content, str) and content.strip() == expected_id:
        return expected_id
    # In a wrapped ACK, data identifies the original message while the
    # outer messageId can belong to the control frame itself.
    for source in (content, ack.get("data"), ack):
        if not isinstance(source, Mapping):
            continue
        for key in (
            "ackMessageId", "ack_message_id", "originalMessageId",
            "original_message_id", "messageId", "message_id",
        ):
            value = source.get(key)
            if value is not None and str(value).strip():
                return str(value).strip()
    content = ack.get("content")
    if legacy_content and isinstance(content, str):
        return content.strip()
    return ""


def _normalize_jd_quote(raw_quote: Any) -> Optional[dict[str, Any]]:
    """Convert a Web or OpenAPI quote dictionary into APK v162 ``QuoteInfo``."""
    if not isinstance(raw_quote, Mapping):
        return None
    inner = raw_quote.get("quote") if isinstance(raw_quote.get("quote"), Mapping) else raw_quote
    if not isinstance(inner, Mapping):
        return None

    def clean_str(val: Any, max_len: int) -> str:
        text = str(val or "").strip()
        if not text:
            return ""
        text = "".join(ch for ch in text if ord(ch) >= 32 or ch in "\n\t")
        return text[:max_len]

    mid = clean_str(
        inner.get("messageId")
        or inner.get("message_id")
        or inner.get("messageID")
        or inner.get("id"),
        256,
    )
    content = clean_str(
        inner.get("content")
        or inner.get("text")
        or inner.get("preview")
        or inner.get("messageAbstract"),
        500,
    )
    sender_raw = (
        inner.get("fromUserId")
        if inner.get("fromUserId") is not None
        else inner.get("sender_uid")
        if inner.get("sender_uid") is not None
        else inner.get("senderUid")
        if inner.get("senderUid") is not None
        else inner.get("from")
    )
    sender_id: Optional[int] = None
    try:
        cand_uid = int(str(sender_raw or "").strip())
        if cand_uid > 0:
            sender_id = cand_uid
    except (TypeError, ValueError):
        sender_id = None
    sender_nick = clean_str(
        inner.get("fromUserNickname")
        or inner.get("sender_name")
        or inner.get("senderName")
        or inner.get("messageSender"),
        120,
    )
    raw_kind = clean_str(
        inner.get("type") or inner.get("kind") or inner.get("messageType") or "TEXT",
        32,
    ).upper()
    kind_map = {
        "TEXT": "TEXT",
        "IMAGE": "IMAGE",
        "PICTURE": "IMAGE",
        "AUDIO": "VOICE",
        "VOICE": "VOICE",
        "SOUND": "VOICE",
        "VIDEO": "VIDEO",
        "FILE": "FILE",
        "FACE": "STICKER",
        "STICKER": "STICKER",
        "EMOJI": "STICKER",
        "LOCATION": "LOCATION",
    }
    jd_type = kind_map.get(raw_kind, "TEXT")
    thumb = clean_str(inner.get("thumbnailUrl") or inner.get("thumbnail_url"), 2048)
    if thumb and not (thumb.startswith("https://") or thumb.startswith("http://")):
        thumb = ""
    if not mid and not content:
        return None
    out: dict[str, Any] = {"type": jd_type, "content": content}
    if mid:
        out["messageId"] = mid
    if sender_id is not None:
        out["fromUserId"] = sender_id
    if sender_nick:
        out["fromUserNickname"] = sender_nick
    if thumb:
        out["thumbnailUrl"] = thumb
    return out


@dataclass
class JdChatResult:
    ok: bool
    status_code: int = 0
    data: Any = None
    error_info: str = ""
    raw: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "status": self.status_code,
            "error": self.error_info or None,
            "data": self.data,
        }


class JdChatClient:
    """Small, token-aware client for the OpenAPI chat endpoints."""

    @staticmethod
    def message_id_for_client(sender_id: str, receiver_id: str, client_message_id: str) -> str:
        """Keep one provider identity for one Web send attempt and its retries."""
        client_id = str(client_message_id or "").strip()[:512]
        if not client_id:
            return str(uuid.uuid4())
        return str(uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"bbw:jd-chat:{sender_id}:{receiver_id}:{client_id}",
        ))

    def __init__(self, token: str = "", *, session: Any = None, base_url: str = JD_CHAT_BASE, timeout: float = 8.0):
        self.token = str(token or "").strip()
        self.session = session
        self.base_url = str(base_url or JD_CHAT_BASE).rstrip("/")
        self.timeout = float(timeout)
        self._http = httpx.Client(follow_redirects=True, verify=ssl.create_default_context())
        self._live_lock = threading.RLock()
        self._live_receiver = None
        # A peer read may overlap an outgoing message waiting for its ACK.
        # A second connection with the same device can replace that socket.
        # Reuse a separate control device for this runtime, never per message.
        self._receipt_device = "web-read-" + uuid.uuid4().hex[:24]
        self._closed = False

    def close(self) -> None:
        with self._live_lock:
            self._closed = True
            if self._live_receiver is not None:
                self._live_receiver.close()
                self._live_receiver = None
        self._http.close()

    def is_live_connected(self) -> bool:
        with self._live_lock:
            receiver = self._live_receiver
            return bool(
                not self._closed
                and receiver is not None
                and getattr(receiver, "_connected", False) is True
            )

    def poll_live(self, cursor: str = "", *, limit: int = 50) -> dict[str, Any]:
        """Start/reuse a receive-only stream for this authenticated runtime."""
        from .jd_realtime import JdRealtimeReceiver

        uid = str(getattr(self.session, "uid", "") or "").strip()
        token = self._access_token()
        if not uid.isascii() or not uid.isdecimal() or int(uid) <= 0 or token in {"", "0"}:
            raise ValueError("JD live identity is unavailable")
        with self._live_lock:
            if self._closed:
                raise RuntimeError("JD runtime is closed")
            receiver = self._live_receiver
            if receiver is not None and not receiver.matches(uid, token):
                receiver.close()
                receiver = self._live_receiver = None
            if receiver is None:
                receiver = JdRealtimeReceiver(
                    uid=uid, token=token, base_url=self.base_url,
                    device_id=str(getattr(self.session, "device_id", "") or ""),
                )
                self._live_receiver = receiver
            return receiver.poll(cursor, limit=limit)

    def poll_live_controls(self, cursor: str = "", *, limit: int = 50) -> dict[str, Any]:
        with self._live_lock:
            if self._closed or self._live_receiver is None:
                return {"items": [], "cursor": ""}
            poll_ctrl = getattr(self._live_receiver, "poll_controls", None)
            if not callable(poll_ctrl):
                return {"items": [], "cursor": ""}
            return poll_ctrl(cursor, limit=limit)

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        params: Any = None,
        timeout: Optional[float] = None,
    ) -> JdChatResult:
        sending_text = method == "POST" and path == "/api/im/messages/send"
        token = self._access_token()
        if not token:
            return JdChatResult(
                False, data={"delivery_not_sent": True} if sending_text else None,
                error_info="当前会话缺少聊天 token",
            )
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        if json_body is not None:
            headers["Content-Type"] = "application/json"
        try:
            request_timeout = self.timeout
            if timeout is not None:
                try:
                    request_timeout = max(0.1, float(timeout))
                except (TypeError, ValueError, OverflowError):
                    request_timeout = self.timeout
            with measure_upstream_call():
                response = self._http.request(
                    method, self.base_url + "/" + path.lstrip("/"),
                    headers=headers, json=json_body, params=params, timeout=request_timeout,
                    # A redirect could replay the POST or fail connecting *after*
                    # the first hop accepted it. Only classify a single attempt.
                    **({"follow_redirects": False} if sending_text else {}),
                )
            raw = response.text
            try:
                payload = response.json()
            except Exception:
                payload = {"raw": raw}
            if sending_text:
                return self._text_http_result(response.status_code, payload, raw)
            ok = 200 <= response.status_code < 300
            if isinstance(payload, dict):
                # APIs in different deployments use either success/ok or code.
                if payload.get("ok") is False or payload.get("success") is False:
                    ok = False
                code = payload.get("code")
                try:
                    if code is not None and int(code) >= 400:
                        ok = False
                except (TypeError, ValueError):
                    pass
                error = "" if ok else str(payload.get("message") or payload.get("error") or payload.get("errorInfo") or "")
            else:
                error = "" if ok else raw[:500]
            return JdChatResult(ok, response.status_code, payload, error, raw)
        except Exception as exc:
            if sending_text:
                # A write timeout, a lost response, or a decode error does not
                # prove the server failed to receive our non-idempotent POST.
                before_write = isinstance(exc, (httpx.PoolTimeout, httpx.ConnectTimeout, httpx.ConnectError))
                marker = "delivery_not_sent" if before_write else "delivery_uncertain"
                return JdChatResult(False, -1, {marker: True}, "聊天服务连接异常")
            return JdChatResult(False, -1, error_info=str(exc))

    @staticmethod
    def _text_http_result(status: int, payload: Any, raw: str) -> JdChatResult:
        """Preserve the delivery boundary even when an intermediary replies."""
        envelope = payload if isinstance(payload, Mapping) else {}
        parts = [part for part in (envelope, envelope.get("data")) if isinstance(part, Mapping)]
        message_id = ""
        for part in parts:
            value = part.get("messageId") or part.get("message_id")
            if type(value) in (str, int) and str(value).strip():
                message_id = str(value).strip()[:512]
                break
        receipt = {"messageId": message_id} if message_id else {}
        if 400 <= status < 500 and status != 408:
            return JdChatResult(False, status, {**receipt, "delivery_rejected": True}, "消息服务拒绝发送")
        try:
            code = int(str(envelope.get("code")))
        except (TypeError, ValueError, OverflowError):
            code = None
        decision = _ack_decision(envelope, websocket=False)
        if 200 <= status < 300 and status != 202 and decision != "pending":
            if decision == "rejected":
                return JdChatResult(False, status, {**receipt, "delivery_rejected": True}, "消息服务拒绝发送")
            if message_id or envelope.get("ok") is True or envelope.get("success") is True or code in (0, 200):
                return JdChatResult(True, status, payload, raw=raw)
        # Empty/invalid 2xx, 202, redirects, 408 and 5xx are not negative ACKs.
        return JdChatResult(False, status, {**receipt, "delivery_uncertain": True}, "消息发送结果待确认")

    def upload_single_file(
        self,
        file_bytes: bytes,
        *,
        filename: str,
        content_type: str,
        directory: str = "chat/images",
        timeout: Optional[float] = None,
    ) -> JdChatResult:
        """Upload one file through APK v162 ``POST /api/upload/single?directory=...``."""
        token = self._access_token()
        if not token:
            return JdChatResult(False, error_info="当前会话缺少聊天 token")
        raw_bytes = bytes(file_bytes or b"")
        if not raw_bytes:
            return JdChatResult(False, 400, error_info="上传文件内容为空")
        safe_name = str(filename or "image.jpg").replace("\\", "/").rsplit("/", 1)[-1].strip()
        if not safe_name or any(ord(ch) < 32 for ch in safe_name):
            safe_name = "image.jpg"
        safe_mime = str(content_type or "application/octet-stream").split(";", 1)[0].strip() or "application/octet-stream"
        safe_dir = str(directory or "chat/images").strip() or "chat/images"
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        request_timeout = max(self.timeout, 45.0)
        if timeout is not None:
            try:
                request_timeout = max(1.0, float(timeout))
            except (TypeError, ValueError, OverflowError):
                request_timeout = max(self.timeout, 45.0)
        try:
            with measure_upstream_call():
                response = self._http.post(
                    self.base_url + "/api/upload/single",
                    params={"directory": safe_dir},
                    headers=headers,
                    files={"file": (safe_name, raw_bytes, safe_mime)},
                    timeout=request_timeout,
                )
            raw = response.text
            try:
                payload = response.json()
            except Exception:
                payload = {"raw": raw}
            ok = 200 <= response.status_code < 300
            error = ""
            vo: dict[str, Any] = {}
            if isinstance(payload, Mapping):
                if payload.get("ok") is False or payload.get("success") is False:
                    ok = False
                code = payload.get("code")
                if code is not None:
                    try:
                        if int(code) != 200:
                            ok = False
                    except (TypeError, ValueError):
                        ok = False
                nested = payload.get("data")
                if isinstance(nested, Mapping):
                    vo = dict(nested)
                elif "url" in payload:
                    vo = dict(payload)
                if not ok:
                    error = str(
                        payload.get("message")
                        or payload.get("error")
                        or payload.get("errorInfo")
                        or ""
                    )[:300]
            else:
                ok = False
                error = raw[:300]
            if not ok:
                return JdChatResult(False, response.status_code, payload, error or "文件上传失败", raw)
            url = _safe_jd_attachment_url(vo.get("url"))
            if not url:
                return JdChatResult(False, 502, payload, "上传服务未返回有效的媒体地址", raw)
            raw_versions = vo.get("versions")
            versions: dict[str, str] = {}
            if isinstance(raw_versions, Mapping):
                for k, v in list(raw_versions.items())[:12]:
                    key_str = str(k or "").strip()
                    safe_v = _safe_jd_attachment_url(v)
                    if key_str and len(key_str) <= 64 and safe_v:
                        versions[key_str] = safe_v
            thumbnail_url = (
                versions.get("thumbnail")
                or versions.get("_q30")
                or _safe_jd_attachment_url(vo.get("thumbnailUrl") or vo.get("thumbnail_url"))
                or url
            )

            def _positive_int(val: Any, default: int = 0) -> int:
                try:
                    num = int(val)
                    return num if num > 0 else default
                except (TypeError, ValueError, OverflowError):
                    return default

            normalized = {
                "id": str(vo.get("id") or "").strip()[:128],
                "url": url,
                "thumbnailUrl": thumbnail_url,
                "thumbnail_url": thumbnail_url,
                "mimeType": str(vo.get("mimeType") or vo.get("mime_type") or safe_mime).strip()[:160] or safe_mime,
                "fileName": str(vo.get("originalName") or vo.get("filename") or safe_name).strip()[:255] or safe_name,
                "size": _positive_int(vo.get("size") if vo.get("size") is not None else vo.get("propertySize"), len(raw_bytes)),
                "width": _positive_int(vo.get("width"), 0),
                "height": _positive_int(vo.get("height"), 0),
                "versions": versions,
            }
            return JdChatResult(True, response.status_code, normalized, "", raw)
        except Exception as exc:
            return JdChatResult(False, -1, error_info=str(exc))

    @staticmethod
    def _ws_definitely_unwritten(result: Any) -> bool:
        """Only an explicit local pre-write failure permits the HTTP fallback."""
        receipt = result.to_dict() if isinstance(result, JdChatResult) else result
        if not isinstance(receipt, Mapping) or receipt.get("ok") is not False:
            return False
        status = receipt.get("status_code") or receipt.get("status")
        data = receipt.get("data")
        if status not in (0, None) or not isinstance(data, Mapping) or data.get("ws_sent") is not False:
            return False
        # A background send may still be in flight even when ws_sent is
        # false. Any contradictory receipt takes precedence over that flag.
        if receipt.get("success") is True:
            return False
        stack = [(receipt, 0)]
        while stack:
            part, depth = stack.pop()
            if not isinstance(part, Mapping):
                continue
            if depth > 5 or part.get("ack") is not None or any(part.get(key) for key in (
                "ws_sent", "wsSent", "delivery_uncertain", "deliveryUncertain", "delivery_rejected",
                "deliveryRejected", "delivery", "pending", "processing", "queued",
            )):
                return False
            if part is not receipt:
                if any(key in part for key in ("code", "ok", "success", "error")):
                    return False
                # Our own draft carries status=SENT even before connecting.
                draft = data.get("data") is part and data.get("ws_stage") == "connect"
                if part.get("status") not in (None, "") and not (draft and part["status"] == "SENT"):
                    return False
            stack.extend((part[key], depth + 1) for key in ("data", "result", "payload") if key in part)
        return True

    def send_text(
        self,
        sender_id: str,
        receiver_id: str,
        content: str,
        *,
        client_message_id: str = "",
        quote: Optional[Mapping[str, Any]] = None,
    ) -> JdChatResult:
        """Send via the APK-compatible WebSocket, with legacy HTTP fallback.

        ``client_message_id`` is an idempotency/correlation hint from the Web
        client.  JD's wire model still owns the UUID ``messageId``; the hint is
        carried as ``clientMessageId`` when the WebSocket accepts unknown JSON
        members and is echoed by the BFF, allowing optimistic rows to converge
        without changing the APK protocol.
        """
        ws_sender = self.send_text_ws
        # Bind before invoking so an older injected adapter lacking the new
        # optional keyword is selected without a speculative first send.  A
        # TypeError raised *inside* a compatible implementation must not cause
        # a second invocation (and therefore cannot create a duplicate).
        try:
            ws_kwargs: dict[str, Any] = {"client_message_id": client_message_id}
            if quote is not None:
                ws_kwargs["quote"] = quote
            try:
                inspect.signature(ws_sender).bind(sender_id, receiver_id, content, **ws_kwargs)
            except (TypeError, ValueError, AttributeError):
                if quote:
                    return JdChatResult(False, 0, {"ws_sent": False}, "当前通道不支持引用")
                result = ws_sender(sender_id, receiver_id, content)
            else:
                result = ws_sender(sender_id, receiver_id, content, **ws_kwargs)
        except Exception as exc:
            # An implementation exception after invocation does not prove the
            # frame was rejected.  Report an indeterminate delivery so direct
            # callers and the BFF both suppress any second provider send.
            return JdChatResult(
                False,
                502,
                {
                    "delivery_uncertain": True,
                    "ws_sent": True,
                    "messageId": self.message_id_for_client(sender_id, receiver_id, client_message_id),
                    "clientMessageId": str(client_message_id or ""),
                    "client_message_id": str(client_message_id or ""),
                },
                str(exc),
            )
        if result is None:
            return JdChatResult(False, 502, {"delivery_uncertain": True}, "消息发送结果待确认")
        # The legacy HTTP schema has no quote field. Return the proven
        # pre-write failure to the caller, which may have a capable transport.
        if quote or not self._ws_definitely_unwritten(result):
            return result
        try:
            sender, receiver = int(str(sender_id)), int(str(receiver_id))
        except (TypeError, ValueError):
            return result
        text = str(content or "").strip()
        if not text:
            return result
        return self._request(
            "POST", "/api/im/messages/send",
            json_body={"senderId": sender, "receiverId": receiver, "content": text},
        )

    def send_text_ws(
        self,
        sender_id: str,
        receiver_id: str,
        content: str,
        *,
        device_id: str = "",
        client_message_id: str = "",
        quote: Optional[Mapping[str, Any]] = None,
    ) -> JdChatResult:
        """Send through the same WebSocket path used by APK v162."""
        token = self._access_token()
        try:
            sender, receiver = int(str(sender_id)), int(str(receiver_id))
        except (TypeError, ValueError):
            return JdChatResult(False, 400, {"delivery_rejected": True}, "聊天用户 ID 必须是数字")
        if not str(content or "").strip():
            return JdChatResult(False, 400, {"delivery_rejected": True}, "消息内容为空")
        if not token:
            return JdChatResult(False, 0, {"ws_sent": False}, "聊天凭证为空")
        client_id = str(client_message_id or "").strip()[:512]
        message: dict[str, Any] = {
            "messageId": self.message_id_for_client(sender_id, receiver_id, client_id),
            "fromUserId": sender, "toUserId": receiver,
            "content": str(content).strip(), "type": "TEXT",
            "timestamp": int(time.time() * 1000), "status": "SENT",
        }
        normalized_quote = _normalize_jd_quote(quote)
        if quote and normalized_quote is None:
            return JdChatResult(False, 0, {"ws_sent": False}, "当前通道无法保留该引用")
        if normalized_quote is not None:
            message["quote"] = normalized_quote
        if client_id:
            # The Android ChatMessage DTO has no client id field, but the JD
            # WebSocket endpoint is tolerant of additional JSON members.  It
            # is useful on deployments that persist metadata and harmless on
            # deployments that discard it.
            message["clientMessageId"] = client_id
        return self._send_ws_chat_message(
            message,
            sender_id=sender_id,
            token=token,
            device_id=device_id,
            client_id=client_id,
        )

    def send_image(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        image_url: str,
        thumbnail_url: str = "",
        mime_type: str = "image/jpeg",
        file_name: str = "",
        size: int = 0,
        width: int = 0,
        height: int = 0,
        versions: Optional[Mapping[str, Any]] = None,
        attachment_id: str = "",
        client_message_id: str = "",
    ) -> JdChatResult:
        """Send an APK v162 ``IMAGE`` message over the JD WebSocket.

        Unlike text, legacy ``/api/im/messages/send`` only accepts plain text
        fields, so rich messages must not fall back to that endpoint.
        """
        ws_sender = self.send_image_ws
        try:
            return ws_sender(
                sender_id,
                receiver_id,
                image_url=image_url,
                thumbnail_url=thumbnail_url,
                mime_type=mime_type,
                file_name=file_name,
                size=size,
                width=width,
                height=height,
                versions=versions,
                attachment_id=attachment_id,
                client_message_id=client_message_id,
            )
        except Exception as exc:
            return JdChatResult(
                False,
                502,
                {
                    "delivery_uncertain": True,
                    "ws_sent": True,
                    "messageId": self.message_id_for_client(sender_id, receiver_id, client_message_id),
                    "clientMessageId": str(client_message_id or ""),
                    "client_message_id": str(client_message_id or ""),
                },
                str(exc),
            )

    def send_image_ws(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        image_url: str,
        thumbnail_url: str = "",
        mime_type: str = "image/jpeg",
        file_name: str = "",
        size: int = 0,
        width: int = 0,
        height: int = 0,
        versions: Optional[Mapping[str, Any]] = None,
        attachment_id: str = "",
        device_id: str = "",
        client_message_id: str = "",
    ) -> JdChatResult:
        """Send an ``IMAGE`` ChatMessage with APK-compatible ``Attachment`` over ``/ws/chat``."""
        token = self._access_token()
        try:
            sender, receiver = int(str(sender_id)), int(str(receiver_id))
        except (TypeError, ValueError):
            return JdChatResult(False, 400, {"delivery_rejected": True}, "聊天用户 ID 必须是数字")
        safe_url = _safe_jd_attachment_url(image_url)
        if not token or not safe_url:
            return JdChatResult(False, 0, {"delivery_not_sent": True}, "聊天凭证或图片地址为空")
        safe_thumb = _safe_jd_attachment_url(thumbnail_url) or safe_url
        safe_mime = str(mime_type or "image/jpeg").split(";", 1)[0].strip()[:160] or "image/jpeg"
        safe_name = str(file_name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()[:255]
        safe_name = "".join(ch for ch in safe_name if ord(ch) >= 32)
        att_id = str(attachment_id or "").strip()[:128] or str(uuid.uuid4())
        att_id = "".join(ch for ch in att_id if ord(ch) >= 32) or str(uuid.uuid4())
        attachment: dict[str, Any] = {
            "id": att_id,
            "url": safe_url,
            "thumbnailUrl": safe_thumb,
            "mimeType": safe_mime,
        }
        if safe_name:
            attachment["fileName"] = safe_name
        try:
            size_int = int(size or 0)
        except (TypeError, ValueError, OverflowError):
            size_int = 0
        if size_int > 0:
            attachment["size"] = size_int
        try:
            width_int = int(width or 0)
        except (TypeError, ValueError, OverflowError):
            width_int = 0
        try:
            height_int = int(height or 0)
        except (TypeError, ValueError, OverflowError):
            height_int = 0
        if width_int > 0:
            attachment["width"] = width_int
        if height_int > 0:
            attachment["height"] = height_int
        if isinstance(versions, Mapping):
            clean_versions = {
                str(k).strip(): _safe_jd_attachment_url(v)
                for k, v in list(versions.items())[:12]
                if str(k or "").strip() and len(str(k).strip()) <= 64 and _safe_jd_attachment_url(v)
            }
            if clean_versions:
                attachment["versions"] = clean_versions

        client_id = str(client_message_id or "").strip()[:512]
        message: dict[str, Any] = {
            "messageId": self.message_id_for_client(sender_id, receiver_id, client_id),
            "fromUserId": sender,
            "toUserId": receiver,
            "content": "",
            "type": "IMAGE",
            "timestamp": int(time.time() * 1000),
            "status": "SENT",
            "attachments": [attachment],
        }
        if client_id:
            message["clientMessageId"] = client_id
        return self._send_ws_chat_message(
            message,
            sender_id=sender_id,
            token=token,
            device_id=device_id,
            client_id=client_id,
        )

    def _send_ws_chat_message(
        self,
        message: dict[str, Any],
        *,
        sender_id: str,
        token: str,
        device_id: str = "",
        client_id: str = "",
    ) -> JdChatResult:
        session_device = str(getattr(self.session, "device_id", "") or "").strip()
        if not session_device:
            seed = str(getattr(self.session, "uid", "") or sender_id or token)
            session_device = "web-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]
            if self.session is not None:
                try:
                    self.session.device_id = session_device
                except Exception:
                    pass
        effective_device = str(device_id or session_device or "web").strip() or session_device
        ws_base = self.base_url.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
        if "test.banghua.xin" in ws_base and "testchat.banghua.xin" not in ws_base:
            ws_base = ws_base.replace("test.banghua.xin", "testchat.banghua.xin")
        url = ws_base.rstrip("/") + "/ws/chat?token=" + urllib.parse.quote(token, safe="") + "&deviceId=" + urllib.parse.quote(effective_device, safe="")
        # Keep send state outside the coroutine: ``asyncio.run`` may execute
        # in a worker thread and an exception can escape before ``run``
        # returns its control mapping.  The caller still needs to know whether
        # a frame reached the socket so it never performs a duplicate HTTP
        # retry after an ambiguous post-write failure.
        delivery_state = {"send_started": False, "sent": False}
        async def run() -> Any:
            # ``send_started`` deliberately flips before awaiting the write.
            # If the coroutine raises at that boundary, delivery is still
            # ambiguous and a second attempt must not be made.
            sent = False
            send_started = False
            outcome = None
            try:
                import websockets
                from .jd_realtime import websocket_headers
                ws_cm = websockets.connect(
                    url,
                    **websocket_headers(websockets.connect, token),
                    ping_interval=30,
                    close_timeout=0.08,
                )
                async with ws_cm as ws:
                    # Once the frame has been handed to the socket, a timeout
                    # or malformed ACK is an *ambiguous* delivery outcome.
                    # Returning that state lets send_text avoid issuing a
                    # second HTTP message (which would create duplicates).
                    send_started = True
                    delivery_state["send_started"] = True
                    await ws.send(
                        json.dumps(message, ensure_ascii=False, separators=(",", ":"))
                    )
                    sent = True
                    delivery_state["sent"] = True
                    try:
                        # Notifications and stale ACKs do not consume a frame
                        # count, nor can a busy socket extend the wait forever.
                        ack_deadline = time.monotonic() + SEND_ACK_WAIT_SECONDS
                        while True:
                            remaining = ack_deadline - time.monotonic()
                            if remaining <= 0:
                                raise asyncio.TimeoutError
                            raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
                            wrapper = _ws_json_object(raw)
                            if wrapper is None:
                                continue
                            kind, item = _ack_frame(wrapper)
                            if not kind or _ack_message_id(
                                item, message["messageId"], legacy_content=kind == "ACK",
                            ) != message["messageId"]:
                                continue
                            if wrapper is not item:
                                decision = _ack_decision(wrapper)
                                if decision != "confirmed":
                                    item = {**item, "delivery_" + (
                                        "rejected" if decision == "rejected" else "uncertain"
                                    ): True}
                            outcome = {"_ack": item, "_sent": sent}
                            break
                    except asyncio.TimeoutError:
                        outcome = {"_timeout": True, "_sent": sent}
            except Exception as exc:
                # A close handshake failure cannot undo an ACK, a rejection
                # or an expired ACK deadline. Only a pre-write failure may
                # allow the text sender to try the legacy HTTP endpoint.
                if outcome is None:
                    return {
                        "_transport_error": str(exc),
                        "_sent": bool(sent or send_started),
                        "_stage": "await_ack" if sent else "write" if send_started else "connect",
                    }
            return outcome

        try:
            with measure_upstream_call():
                try:
                    asyncio.get_running_loop()
                except RuntimeError:
                    ack = asyncio.run(run())
                else:
                    box: list[Any] = []
                    errors: list[BaseException] = []
                    def worker() -> None:
                        try:
                            box.append(asyncio.run(run()))
                        except BaseException as exc:
                            errors.append(exc)
                    thread = threading.Thread(target=worker, daemon=True)
                    thread.start(); thread.join(self.timeout + 2)
                    if errors:
                        raise errors[0]
                    if not box:
                        sent = bool(
                            delivery_state.get("sent")
                            or delivery_state.get("send_started")
                        )
                        return JdChatResult(
                            False,
                            504,
                            {
                                "data": message,
                                "ack": None,
                                "delivery_uncertain": True,
                                "ws_sent": sent,
                            },
                            "WebSocket send timed out",
                        )
                    ack = box[0]
            if isinstance(ack, Mapping) and ack.get("_timeout"):
                return JdChatResult(
                    False,
                    504,
                    {
                        "data": message,
                        "ack": None,
                        "delivery_uncertain": True,
                        "ws_sent": bool(ack.get("_sent", True)),
                    },
                    "服务器未返回消息确认",
                )
            if isinstance(ack, Mapping) and "_transport_error" in ack:
                sent = bool(ack.get("_sent"))
                return JdChatResult(
                    False,
                    502 if sent else 0,
                    {
                        "data": message,
                        "ack": None,
                        "delivery_uncertain": sent,
                        "ws_sent": sent,
                        "ws_stage": ack["_stage"],
                    },
                    str(ack.get("_transport_error") or "WebSocket 连接失败"),
                )
            if not isinstance(ack, Mapping):
                # ``run`` should always return a control mapping.  Treat an
                # unexpected value as an ambiguous post-write outcome rather
                # than accidentally reporting success and/or retrying.
                return JdChatResult(
                    False,
                    502,
                    {
                        "data": message,
                        "ack": ack,
                        "delivery_uncertain": True,
                        "ws_sent": True,
                    },
                    "服务器未返回有效消息确认",
                )
            if isinstance(ack, Mapping):
                ack = dict(ack)
                if "_ack" in ack:
                    ack = ack.get("_ack")
                    if not isinstance(ack, Mapping):
                        return JdChatResult(
                            False,
                            502,
                            {
                                "data": message,
                                "ack": ack,
                                "delivery_uncertain": True,
                                "ws_sent": True,
                            },
                            "服务器未返回有效消息确认",
                        )
                    ack = dict(ack)
                ack_type = str(
                    ack.get("type")
                    or ack.get("messageType")
                    or ack.get("message_type")
                    or ""
                ).upper()
                ack_id = _ack_message_id(ack, message["messageId"], legacy_content=ack_type == "ACK")
                decision = _ack_decision(ack)
                if ack_id == message["messageId"] and decision == "rejected":
                    return JdChatResult(
                        False,
                        502,
                        {
                            "data": message,
                            "ack": ack,
                            "delivery_uncertain": False,
                            "delivery_rejected": True,
                            "ws_sent": True,
                        },
                        str(
                            ack.get("content")
                            or ack.get("message")
                            or "消息服务器拒绝发送"
                        ),
                    )
                if decision != "confirmed" or ack_type != "ACK" or ack_id != message["messageId"]:
                    return JdChatResult(
                        False,
                        502,
                        {
                            "data": message,
                            "ack": ack,
                            "delivery_uncertain": True,
                            "ws_sent": True,
                        },
                        "服务器未确认本条消息",
                    )
            return JdChatResult(
                True,
                200,
                {
                    "data": message,
                    "ack": ack,
                    "messageId": message["messageId"],
                    "message_id": message["messageId"],
                    "clientMessageId": client_id,
                    "client_message_id": client_id,
                    "delivery_uncertain": False,
                    "ws_sent": True,
                },
            )
        except Exception as exc:
            # Preserve the post-write uncertainty marker even for failures
            # outside ``run`` (event-loop setup, thread orchestration, or
            # malformed ACK processing).  Without this, ``send_text`` would
            # incorrectly fall back to HTTP and deliver the same text twice.
            sent = bool(
                delivery_state.get("sent") or delivery_state.get("send_started")
            )
            return JdChatResult(
                False,
                502 if sent else 0,
                {
                    "data": message,
                    "ack": None,
                    "delivery_uncertain": sent,
                    "ws_sent": sent,
                },
                str(exc),
            )

    def history(
        self,
        *,
        peer_id: str,
        limit: int = 50,
        before: Optional[int] = None,
        before_seq: Optional[int] = None,
        timeout: Optional[float] = None,
        deadline: Any = None,
        **_kwargs: Any,
    ) -> JdChatResult:
        """Fetch a C2C history page (partnerId is required by v162 API)."""
        del deadline, _kwargs
        try:
            params = {"partnerId": int(str(peer_id)), "limit": int(limit)}
            if before is not None:
                params["before"] = int(before)
            if before_seq is not None:
                params["beforeSeq"] = int(before_seq)
        except (TypeError, ValueError):
            return JdChatResult(False, error_info="聊天用户 ID 必须是数字")
        return self._request("GET", "/api/messages/history", params=params, timeout=timeout)

    def conversations(
        self,
        *,
        limit: Optional[int] = None,
        timeout: Optional[float] = None,
        deadline: Any = None,
        **_kwargs: Any,
    ) -> JdChatResult:
        """Fetch the APK v162 conversation summary list.

        The current Retrofit endpoint has no required query parameters and
        returns a bare ``List<ChatMessage>``.  ``limit`` is optional for local
        deployments that expose pagination; it is omitted by default to match
        the APK request exactly.
        """

        del deadline, _kwargs
        params = None
        if limit is not None:
            try:
                params = {"limit": max(1, int(limit))}
            except (TypeError, ValueError, OverflowError):
                return JdChatResult(False, error_info="会话数量参数无效")
        return self._request(
            "GET",
            "/api/messages/conversations",
            params=params,
            timeout=timeout,
        )

    def mark_conversation_read(
        self,
        *,
        peer_id: str,
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> JdChatResult:
        """Clear JD's authoritative unread count for one C2C conversation."""
        del deadline
        try:
            partner = int(str(peer_id))
            if partner <= 0:
                raise ValueError
        except (TypeError, ValueError):
            return JdChatResult(False, error_info="对方用户 ID 格式不正确")
        return self._request(
            "POST", f"/api/messages/conversations/{partner}/read", timeout=timeout,
        )

    def mark_all_conversations_read(
        self,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> JdChatResult:
        """Clear JD unread counts account-wide for the explicit 'read all' action."""
        del deadline
        return self._request(
            "POST", "/api/messages/conversations/read-all", timeout=timeout,
        )

    def send_read_receipt_ws(
        self,
        sender_id: str,
        peer_ids: Any,
        *,
        read_message_id: str = "",
        device_id: str = "",
        timeout: Optional[float] = None,
    ) -> JdChatResult:
        """Send APK v162 WebSocket READ_RECEIPT control frame(s) to advance message status."""
        token = self._access_token()
        raw_sender = str(sender_id or getattr(self.session, "uid", "") or "").strip()
        try:
            sender = int(raw_sender)
            if sender <= 0:
                raise ValueError
        except (TypeError, ValueError):
            return JdChatResult(False, error_info="发送方聊天用户 ID 必须是正整数")
        if isinstance(peer_ids, (str, int)):
            raw_peers = [peer_ids]
        else:
            try:
                raw_peers = list(peer_ids or [])
            except TypeError:
                raw_peers = []
        partners: list[int] = []
        seen_partners: set[int] = set()
        for raw_peer in raw_peers[:100]:
            try:
                partner = int(str(raw_peer).strip())
            except (TypeError, ValueError):
                continue
            if partner <= 0 or partner == sender or partner in seen_partners:
                continue
            seen_partners.add(partner)
            partners.append(partner)
        if not partners:
            return JdChatResult(False, error_info="对方用户 ID 格式不正确")
        if not token or token == "0":
            return JdChatResult(False, error_info="聊天凭证为空")

        content_id = str(read_message_id or "").strip()[:512] if len(partners) == 1 else ""
        now_ms = int(time.time() * 1000)
        frames = [
            {
                "messageId": str(uuid.uuid4()),
                "fromUserId": sender,
                "toUserId": partner,
                "content": content_id,
                "type": "READ_RECEIPT",
                "timestamp": now_ms,
                "status": "SENT",
            }
            for partner in partners
        ]

        effective_device = str(device_id or "").strip() or self._receipt_device
        from .jd_realtime import websocket_base, websocket_headers

        ws_base = websocket_base(self.base_url)
        url = (
            ws_base.rstrip("/")
            + "/ws/chat?token="
            + urllib.parse.quote(token, safe="")
            + "&deviceId="
            + urllib.parse.quote(effective_device, safe="")
        )
        effective_timeout = max(0.5, min(float(timeout or self.timeout or 2.5), 4.0))

        async def run() -> dict[str, Any]:
            import websockets

            ws_cm = websockets.connect(
                url,
                **websocket_headers(websockets.connect, token),
                open_timeout=effective_timeout,
                ping_interval=30,
                close_timeout=0.05,
            )
            sent_ids: list[str] = []
            async with ws_cm as ws:
                for frame in frames:
                    await ws.send(
                        json.dumps(frame, ensure_ascii=False, separators=(",", ":"))
                    )
                    sent_ids.append(frame["messageId"])
                try:
                    # READ_RECEIPT has no mandatory ACK. Within the existing
                    # 30 ms budget, don't let an unrelated first frame hide a NACK.
                    deadline = time.monotonic() + 0.03
                    waiting = set(sent_ids)
                    while waiting and (remaining := deadline - time.monotonic()) > 0:
                        raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
                        item = _ws_json_object(raw)
                        if item is None:
                            continue
                        kind, frame = _ack_frame(item)
                        content = frame.get("content")
                        expected = content.strip() if isinstance(content, str) and content.strip() in waiting else sent_ids[-1]
                        target = _ack_message_id(frame, expected, legacy_content=kind == "ACK")
                        if target not in waiting:
                            continue
                        decision = _ack_decision(item)
                        if decision == "rejected":
                            return {"ok": False, "error": "已读回执被拒绝"}
                        if kind and decision == "pending":
                            return {"ok": False, "error": "已读回执结果待确认"}
                        if kind == "ACK":
                            waiting.discard(target)
                except Exception:
                    pass
            return {
                "ok": True,
                "sent_peers": [str(partner) for partner in partners],
                "message_ids": sent_ids,
            }

        try:
            with measure_upstream_call():
                try:
                    asyncio.get_running_loop()
                except RuntimeError:
                    outcome = asyncio.run(asyncio.wait_for(run(), timeout=effective_timeout + 1.0))
                else:
                    box: dict[str, Any] = {}

                    def worker() -> None:
                        try:
                            box["value"] = asyncio.run(
                                asyncio.wait_for(run(), timeout=effective_timeout + 1.0)
                            )
                        except BaseException as exc:
                            box["error"] = exc

                    thread = threading.Thread(target=worker, daemon=True)
                    thread.start()
                    thread.join(effective_timeout + 1.2)
                    if thread.is_alive():
                        return JdChatResult(False, error_info="已读回执发送超时")
                    if "error" in box:
                        raise box["error"]
                    outcome = box.get("value") or {"ok": False}
        except Exception:
            return JdChatResult(False, error_info="实时已读回执通道暂不可用")

        if not outcome.get("ok"):
            return JdChatResult(False, data=outcome, error_info=str(outcome.get("error") or "已读回执发送失败"))
        return JdChatResult(True, status_code=200, data=outcome)

    def send_read_receipt(
        self,
        *,
        peer_id: str,
        sender_id: str = "",
        read_message_id: str = "",
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> JdChatResult:
        """Send a single C2C WebSocket READ_RECEIPT control frame."""
        del deadline
        return self.send_read_receipt_ws(
            sender_id,
            [peer_id],
            read_message_id=read_message_id,
            timeout=timeout,
        )

    def users_batch(
        self,
        user_ids: Any,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> JdChatResult:
        """Fetch brief user display profiles via APK v162 ``GET /api/users/batch?ids=...``."""
        del deadline
        if isinstance(user_ids, (str, int)):
            raw_list = str(user_ids).split(",")
        else:
            try:
                raw_list = list(user_ids or [])
            except TypeError:
                raw_list = []
        clean_ids: list[str] = []
        seen: set[int] = set()
        for raw_uid in raw_list[:100]:
            try:
                uid_int = int(str(raw_uid).strip())
            except (TypeError, ValueError):
                continue
            if uid_int <= 0 or uid_int in seen:
                continue
            seen.add(uid_int)
            clean_ids.append(str(uid_int))
        if not clean_ids:
            return JdChatResult(True, 200, [])
        return self._request(
            "GET",
            "/api/users/batch",
            params={"ids": ",".join(clean_ids)},
            timeout=timeout,
        )

    def user_profile(
        self,
        user_id: Any,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> JdChatResult:
        """Fetch ``ProfileResponse`` (including ``isOnline`` / ``lastSeenAt``) via ``GET /api/profile/{userId}``."""
        del deadline
        try:
            uid_int = int(str(user_id).strip())
            if uid_int <= 0:
                raise ValueError
        except (TypeError, ValueError):
            return JdChatResult(False, 400, error_info="用户 ID 格式不正确")
        return self._request("GET", f"/api/profile/{uid_int}", timeout=timeout)

    def recall_message(
        self,
        message_id: str,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> JdChatResult:
        """Recall an outgoing JD message via APK v162 ``POST /api/messages/recall/{messageId}``."""
        del deadline
        clean_id = str(message_id or "").strip()
        if (
            not clean_id
            or len(clean_id) > 256
            or "/" in clean_id
            or any(ord(ch) < 33 for ch in clean_id)
        ):
            return JdChatResult(False, 400, error_info="消息标识不合法")
        encoded_id = urllib.parse.quote(clean_id, safe="")
        return self._request(
            "POST",
            f"/api/messages/recall/{encoded_id}",
            timeout=timeout,
        )

    def send_media(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        media_type: str,
        media_url: str,
        thumbnail_url: str = "",
        mime_type: str = "application/octet-stream",
        file_name: str = "",
        size: int = 0,
        duration: float = 0.0,
        width: int = 0,
        height: int = 0,
        versions: Optional[Mapping[str, Any]] = None,
        caption: str = "",
        attachment_id: str = "",
        client_message_id: str = "",
    ) -> JdChatResult:
        """Send an APK v162 ``VOICE`` / ``VIDEO`` / ``FILE`` message over the JD WebSocket."""
        try:
            return self.send_media_ws(
                sender_id,
                receiver_id,
                media_type=media_type,
                media_url=media_url,
                thumbnail_url=thumbnail_url,
                mime_type=mime_type,
                file_name=file_name,
                size=size,
                duration=duration,
                width=width,
                height=height,
                versions=versions,
                caption=caption,
                attachment_id=attachment_id,
                client_message_id=client_message_id,
            )
        except Exception as exc:
            return JdChatResult(
                False,
                502,
                {
                    "delivery_uncertain": True,
                    "ws_sent": True,
                    "messageId": self.message_id_for_client(sender_id, receiver_id, client_message_id),
                    "clientMessageId": str(client_message_id or ""),
                    "client_message_id": str(client_message_id or ""),
                },
                str(exc),
            )

    def send_media_ws(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        media_type: str,
        media_url: str,
        thumbnail_url: str = "",
        mime_type: str = "application/octet-stream",
        file_name: str = "",
        size: int = 0,
        duration: float = 0.0,
        width: int = 0,
        height: int = 0,
        versions: Optional[Mapping[str, Any]] = None,
        caption: str = "",
        attachment_id: str = "",
        device_id: str = "",
        client_message_id: str = "",
    ) -> JdChatResult:
        token = self._access_token()
        try:
            sender, receiver = int(str(sender_id)), int(str(receiver_id))
        except (TypeError, ValueError):
            return JdChatResult(False, 400, {"delivery_rejected": True}, "聊天用户 ID 必须是数字")
        clean_url = str(media_url or "").strip()
        if not token or not clean_url or any(ord(ch) < 33 for ch in clean_url):
            return JdChatResult(False, 0, {"delivery_not_sent": True}, "聊天凭证或媒体地址为空")
        upper_type = str(media_type or "").strip().upper()
        if upper_type == "AUDIO":
            upper_type = "VOICE"
        if upper_type not in {"VOICE", "VIDEO", "FILE"}:
            return JdChatResult(False, 400, error_info="不支持的媒体消息类型")
        client_id = str(client_message_id or "").strip()[:512]
        att_id = str(attachment_id or "").strip()[:128] or str(uuid.uuid4())
        default_mime = (
            "audio/mp4"
            if upper_type == "VOICE"
            else "video/mp4"
            if upper_type == "VIDEO"
            else "application/octet-stream"
        )
        safe_mime = str(mime_type or default_mime).split(";", 1)[0].strip()[:160] or default_mime
        safe_name = "".join(
            ch for ch in str(file_name or "").replace("\\", "/").rsplit("/", 1)[-1].strip() if ord(ch) >= 32
        )[:255]
        attachment: dict[str, Any] = {
            "id": att_id,
            "url": clean_url,
            "mimeType": safe_mime,
        }
        clean_thumb = str(thumbnail_url or "").strip()
        if clean_thumb and not any(ord(ch) < 33 for ch in clean_thumb):
            attachment["thumbnailUrl"] = clean_thumb
        if safe_name:
            attachment["fileName"] = safe_name
        if int(size or 0) > 0:
            attachment["size"] = int(size)
        if upper_type in {"VOICE", "VIDEO"}:
            try:
                dur_val = round(float(duration or 0.0), 2)
                if dur_val > 0:
                    attachment["duration"] = dur_val
            except (TypeError, ValueError):
                pass
        if upper_type == "VIDEO":
            if int(width or 0) > 0:
                attachment["width"] = int(width)
            if int(height or 0) > 0:
                attachment["height"] = int(height)
        if isinstance(versions, Mapping) and versions:
            clean_versions = {
                str(k)[:32]: str(v).strip()
                for k, v in list(versions.items())[:8]
                if str(k).strip()
                and isinstance(v, str)
                and str(v).strip()
                and not any(ord(ch) < 33 for ch in str(v).strip())
            }
            if clean_versions:
                if upper_type == "VOICE":
                    attachment["voiceFormats"] = clean_versions
                else:
                    attachment["versions"] = clean_versions
        content_text = safe_name if upper_type == "FILE" else str(caption or "").strip()[:500]
        message: dict[str, Any] = {
            "messageId": self.message_id_for_client(sender_id, receiver_id, client_id),
            "fromUserId": sender,
            "toUserId": receiver,
            "content": content_text,
            "type": upper_type,
            "timestamp": int(time.time() * 1000),
            "status": "SENT",
            "attachments": [attachment],
        }
        if client_id:
            message["clientMessageId"] = client_id
        return self._send_ws_chat_message(
            message,
            sender_id=sender_id,
            token=token,
            device_id=device_id,
            client_id=client_id,
        )

    def send_sticker(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        sticker_url: str = "",
        sticker_name: str = "",
        sticker_id: str = "",
        mime_type: str = "image/webp",
        client_message_id: str = "",
    ) -> JdChatResult:
        """Send an APK v162 ``STICKER`` message over the JD WebSocket."""
        try:
            return self.send_sticker_ws(
                sender_id,
                receiver_id,
                sticker_url=sticker_url,
                sticker_name=sticker_name,
                sticker_id=sticker_id,
                mime_type=mime_type,
                client_message_id=client_message_id,
            )
        except Exception as exc:
            return JdChatResult(
                False,
                502,
                {
                    "delivery_uncertain": True,
                    "ws_sent": True,
                    "messageId": self.message_id_for_client(sender_id, receiver_id, client_message_id),
                    "clientMessageId": str(client_message_id or ""),
                    "client_message_id": str(client_message_id or ""),
                },
                str(exc),
            )

    def send_sticker_ws(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        sticker_url: str = "",
        sticker_name: str = "",
        sticker_id: str = "",
        mime_type: str = "image/webp",
        device_id: str = "",
        client_message_id: str = "",
    ) -> JdChatResult:
        token = self._access_token()
        try:
            sender, receiver = int(str(sender_id)), int(str(receiver_id))
        except (TypeError, ValueError):
            return JdChatResult(False, 400, {"delivery_rejected": True}, "聊天用户 ID 必须是数字")
        clean_url = str(sticker_url or "").strip()
        clean_name = "".join(ch for ch in str(sticker_name or sticker_id or "").strip() if ord(ch) >= 32)[:120]
        if not token or (not clean_url and not clean_name):
            return JdChatResult(False, 0, {"delivery_not_sent": True}, "表情数据不完整")
        client_id = str(client_message_id or "").strip()[:512]
        message: dict[str, Any] = {
            "messageId": self.message_id_for_client(sender_id, receiver_id, client_id),
            "fromUserId": sender,
            "toUserId": receiver,
            "content": clean_name or "[表情]",
            "type": "STICKER",
            "timestamp": int(time.time() * 1000),
            "status": "SENT",
        }
        if clean_url and not any(ord(ch) < 33 for ch in clean_url):
            message["attachments"] = [
                {
                    "id": str(uuid.uuid4()),
                    "url": clean_url,
                    "mimeType": str(mime_type or "image/webp").split(";", 1)[0].strip()[:80] or "image/webp",
                }
            ]
        if client_id:
            message["clientMessageId"] = client_id
        return self._send_ws_chat_message(
            message,
            sender_id=sender_id,
            token=token,
            device_id=device_id,
            client_id=client_id,
        )

    def stickers(
        self,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> JdChatResult:
        """Fetch custom sticker catalog via APK v162 ``GET /api/stickers``."""
        del deadline
        return self._request("GET", "/api/stickers", timeout=timeout)

    def health(
        self,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> JdChatResult:
        """Probe the JD message service without exposing unread data."""
        del deadline
        return self._request("GET", "/api/messages/unread-count", timeout=timeout)

    def _access_token(self) -> str:
        session = self.session
        # A signed-out or cleared runtime must not reuse a constructor token.
        # Mutable profiles and device fields are never authentication sources.
        general = self.token if session is None else str(getattr(session, "token", "") or "").strip()
        if general in {"", "0"}:
            return ""
        return str(getattr(session, "jd_chat_token", "") or general).strip()


__all__ = [
    "JD_CHAT_BASE",
    "JdChatClient",
    "JdChatResult",
    "extract_collection_rows",
]
