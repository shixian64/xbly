"""Single-attempt outbound chat routing, independent of the HTTP server.

The caller authorizes the pair before creating a sender and applies session
effects only after a confirmed reply. An ambiguous write stops the chain.
"""

from __future__ import annotations

import inspect
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from bbw_prod.message_delivery import DeliveryState, jd_send_state, tim_send_state
from bbw_web.jd_messages import jd_message_quote, message_id, message_sequence, result_dict
from bbw_web.message_quote import encode_message_quote


SendReply = tuple[dict[str, Any], int]


LOGGER = logging.getLogger(__name__)


def _pending_reason(payload: Mapping[str, Any]) -> str:
    """Low-cardinality diagnostics only. No message IDs, frames or exception text."""
    data = payload.get("data")
    status = str(payload.get("status_code") or payload.get("status") or "")
    if isinstance(data, Mapping) and data.get("ws_sent") is True:
        if status == "504":
            return "ack_timeout"
        if isinstance(data.get("ack"), Mapping):
            return "ack_unverified"
        if data.get("ws_stage") == "write":
            return "ws_write_interrupted"
        if data.get("ws_stage") == "await_ack":
            return "ws_ack_interrupted"
        return "ws_unconfirmed"
    if status == "202":
        return "provider_pending"
    return "unverified_response"


def jd_delivery_rejected(result: Any) -> bool:
    return jd_send_state(result_dict(result)) is DeliveryState.REJECTED


def _confirmed_jd_sequence(body: Mapping[str, Any], inner: Mapping[str, Any], key: str) -> str:
    """An ACK can carry its own unrelated position. Only use a matching message."""
    for row in (body, inner):
        if sequence := message_sequence(row):
            if not key or message_id(row) in ("", key):
                return sequence
    ack = body.get("ack")
    if not key or body.get("ws_sent") is not True or not isinstance(ack, Mapping):
        return ""
    if str(ack.get("type") or ack.get("messageType") or ack.get("message_type")).upper() != "ACK":
        return ""
    for row in (ack.get("content"), ack.get("data"), ack):
        if isinstance(row, Mapping) and message_id(row) == key:
            if sequence := message_sequence(row):
                return sequence
    return ""


# Only map provider control fields to fixed, safe labels. An ACK's content is
# usually the original message ID. Neither it nor raw error text is displayable.
_REJECTION_STATUS = {"401": "auth", "403": "access", "413": "size", "429": "rate_limit"}
_REJECTION_HINTS = {
    "rate_limit": "发送太快，请稍后再试",
    "content": "内容未通过审核，请修改后再发",
    "size": "内容过长或附件过大，请调整后再发",
    "access": "当前无法向对方发送消息，请检查聊天权限",
    "auth": "聊天登录已失效，请重新登录",
    "temporary": "消息服务暂时繁忙，请稍后重试",
    "unknown": "这条消息未发出，请稍后重试",
}


def _rejection_reason(payload: Mapping[str, Any]) -> str:
    data = payload.get("data")
    data = data if isinstance(data, Mapping) else {}
    ack = data.get("ack")
    ack = ack if isinstance(ack, Mapping) else {}
    # Do not walk data.data: that is the outbound draft, not a control frame.
    for part in (ack, ack.get("data"), data):
        if not isinstance(part, Mapping):
            continue
        reason = " ".join(
            str(part[key])[:160].lower().replace("-", "_") for key in (
                "errorReason", "error_reason", "rejectReason", "reject_reason", "reason",
                "errorCode", "error_code", "code",
            ) if type(part.get(key)) in (str, int)
        )
        for category, signals in (
            ("content", ("敏感", "违规", "违禁", "审核", "不当内容", "不合规", "屏蔽词",
                         "sensitive", "content_filter", "moderation", "prohibited", "illegal_content")),
            ("size", ("过长", "超长", "过大", "too_long", "too_large", "too long", "too large")),
            ("access", ("权限", "拉黑", "黑名单", "好友", "禁言", "封禁", "限制发言",
                        "blocked", "blacklist", "not_friend", "forbidden", "muted", "banned")),
            ("auth", ("登录失效", "登录过期", "token_expired", "unauthorized")),
            ("rate_limit", ("频繁", "太快", "限流", "频率", "rate_limit", "too_fast", "too_many", "too fast", "too many")),
            ("temporary", ("繁忙", "稍后重试", "系统异常", "内部错误", "busy", "unavailable", "internal_error")),
        ):
            if any(signal in reason for signal in signals):
                return category
        for key in ("errorCode", "error_code", "code", "status"):
            value = str(part.get(key, ""))
            if value in _REJECTION_STATUS:
                return _REJECTION_STATUS[value]
    return _REJECTION_STATUS.get(
        str(payload.get("status_code") or payload.get("status")), "unknown",
    )


def _jd_rejection(result: Any, client_message_id: str) -> dict[str, Any]:
    payload = result_dict(result)
    reason = _rejection_reason(payload)
    body = payload.get("data")
    via = "ws" if isinstance(body, Mapping) and body.get("ws_sent") is True else "other"
    ack = body.get("ack") if isinstance(body, Mapping) else None
    ack = ack if isinstance(ack, Mapping) else {}
    state = str(ack.get("status") or ack.get("type") or "").upper()
    if state not in {"REJECTED", "FAILED", "FAIL", "ERROR", "NACK", "ACK"}:
        state = "other"
    detail = any(ack.get(key) for key in ("errorReason", "error_reason", "reason", "errorCode", "rejectReason"))
    LOGGER.warning("jd_send_rejected via=%s reason=%s ack=%s detail=%s", via, reason, state, bool(detail))
    return {
        "ok": False, "code": "JD_MESSAGE_REJECTED", "retryable": False,
        "error": _REJECTION_HINTS[reason], "rejection_reason": reason, "delivery_rejected": True,
        "source": "jd_chat", "provider": "jd-chat",
        "client_message_id": client_message_id, "message_id": jd_result_message_id(result),
    }


def _pending_send(client_message_id: str, *, provider: str, message_id: str = "") -> dict[str, Any]:
    """An ambiguous provider write must be reconciled from history, not retried."""
    return {
        "ok": True, "accepted": True, "delivery": "pending", "delivery_uncertain": True,
        "code": "JD_MESSAGE_DELIVERY_UNCERTAIN" if provider == "jd-chat" else "TIM_MESSAGE_DELIVERY_UNCERTAIN",
        "error": None, "message": "消息已提交，正在确认", "retryable": False,
        "source": "jd_chat" if provider == "jd-chat" else "tim_rest", "provider": provider,
        "client_message_id": client_message_id, "canonical_message_id": message_id,
        "message_id": message_id, "msg_key": message_id,
    }


def _unknown_jd_receipt(client: Any, sender: str, peer: str, client_message_id: str) -> dict[str, Any]:
    """A sender exception can follow a write. Retain the ID for history reconciliation."""
    receipt: dict[str, Any] = {"delivery_uncertain": True}
    factory = getattr(client, "message_id_for_client", None)
    if callable(factory):
        try:
            receipt["message_id"] = str(factory(sender, peer, client_message_id) or "")
        except Exception:
            pass
    return receipt


def jd_result_message_id(result: Any) -> str:
    payload = result_dict(result)
    candidates = [payload, payload.get("data")]
    if isinstance(candidates[-1], Mapping):
        candidates.append(candidates[-1].get("data"))
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        value = str(
            candidate.get("messageId")
            or candidate.get("message_id")
            or candidate.get("msg_uid")
            or candidate.get("msg_key")
            or ""
        ).strip()
        if value:
            return value
    return ""


def _jd_send_text_once(
    method: Any,
    sender_uid: str,
    receiver_uid: str,
    text: str,
    client_message_id: str,
    quote: Mapping[str, Any] | None = None,
) -> Any:
    """Invoke a JD sender once, adapting old three-argument test doubles.

    Signature binding happens before the call.  Retrying a live invocation
    after catching ``TypeError`` is unsafe because the first call may already
    have written a WebSocket frame.
    """

    kwargs: dict[str, Any] = {"client_message_id": client_message_id}
    if quote:
        kwargs["quote"] = quote
    try:
        inspect.signature(method).bind(sender_uid, receiver_uid, text, **kwargs)
    except (TypeError, ValueError, AttributeError):
        if quote:
            return {"ok": False, "status": 0, "data": {"delivery_not_sent": True}}
        return method(sender_uid, receiver_uid, text)
    return method(
        sender_uid,
        receiver_uid,
        text,
        **kwargs,
    )


def _local_unavailable(message: str) -> SendReply:
    return {
        "ok": False, "code": "LOCAL_MESSAGE_SERVICE_UNAVAILABLE",
        "error": message, "retryable": True,
    }, 503


def _migration_error(reason: str, *, external_failed: bool) -> dict[str, Any]:
    if reason == "peer_not_migrated":
        code = "PEER_NOT_MIGRATED"
        error = (
            "对方尚未完成 Web 消息迁移，当前外部消息通道也无法投递"
            if external_failed else "对方尚未完成 Web 消息迁移，本地通道无法投递"
        )
    else:
        code = "LOCAL_MESSAGE_IDENTITY_NOT_READY"
        error = (
            "当前账号尚未完成 Web 消息迁移，且外部消息通道暂时不可用"
            if external_failed else "当前账号尚未完成 Web 消息迁移"
        )
    return {"ok": False, "code": code, "error": error, "retryable": external_failed}


@dataclass(frozen=True, slots=True)
class ChatSender:
    """Bind the authorized pair and client ID once for the entire write."""

    native: Any
    sender: str
    peer: str
    client_id: str

    def send_text(
        self, text: str, *, quote: Mapping[str, Any], local_only: bool,
        local_sender: Callable | None, history_mirror: Callable[[], dict[str, Any]],
    ) -> SendReply:
        fallback = ""
        if callable(local_sender):
            try:
                outcome = local_sender(self.peer, text, self.client_id, quote)
            except Exception:
                return _local_unavailable("Web 本地消息服务暂时不可用，请稍后重试")
            if isinstance(outcome, Mapping):
                if outcome.get("handled") is True:
                    return dict(outcome.get("payload") or {}), int(outcome.get("status") or 200)
                if outcome.get("handled") is False:
                    fallback = str(outcome.get("reason") or "").strip()
            # Never infer non-delivery from a missing or malformed reply.
            if fallback not in {"peer_not_migrated", "sender_not_migrated"}:
                return _local_unavailable("Web 本地消息服务未返回有效结果")
        if local_only:
            if not fallback:
                return _local_unavailable("Web 本地消息服务未就绪")
            return _migration_error(fallback, external_failed=False), 409

        client = getattr(self.native, "jd_chat", None)
        method = getattr(client, "send_text", None)
        if callable(method):
            state, payload = self._write_jd(lambda: _jd_send_text_once(
                method, self.sender, self.peer, text, self.client_id, quote=quote,
            ))
            if state is not DeliveryState.NOT_SENT:
                return self._jd_reply(state, payload)
        return self._send_tim_text(text, quote, fallback, history_mirror)

    def send_rich(
        self, send: Callable, *, label: str, fields: Mapping[str, Any], **options: Any,
    ) -> SendReply:
        state, payload = self._write_jd(lambda: send(
            self.sender, self.peer, client_message_id=self.client_id, **options,
        ))
        if state is DeliveryState.NOT_SENT:
            return {
                "ok": False, "retryable": True, "client_message_id": self.client_id,
                "source": "jd_chat", "provider": "jd-chat",
                "code": "JD_IMAGE_SEND_FAILED" if fields["kind"] == "image" else "JD_MEDIA_SEND_FAILED",
                "error": f"{label}发送失败，请稍后重试",
            }, 502
        return self._jd_reply(state, payload, fields=fields, label=label)

    def _write_jd(self, write: Callable[[], Any]) -> tuple[DeliveryState, dict[str, Any]]:
        try:
            payload = result_dict(write())
            return jd_send_state(payload), payload
        except Exception:
            # An adapter exception may occur *after* the write. The deterministic
            # upstream ID can still reconcile this request with a later echo.
            receipt = _unknown_jd_receipt(
                getattr(self.native, "jd_chat", None), self.sender, self.peer, self.client_id,
            )
            return DeliveryState.PENDING, receipt

    def _jd_reply(
        self, state: DeliveryState, payload: dict[str, Any], *,
        fields: Mapping[str, Any] | None = None, label: str = "",
    ) -> SendReply:
        if state is DeliveryState.REJECTED:
            return _jd_rejection(payload, self.client_id), 409
        key = jd_result_message_id(payload)
        if state is DeliveryState.PENDING:
            LOGGER.warning("jd_send_pending reason=%s", _pending_reason(payload))
            pending = _pending_send(self.client_id, provider="jd-chat", message_id=key)
            if fields is not None:
                pending.update(fields, message=f"{label}已提交，正在确认")
                pending.update({"from": self.sender, "to": self.peer, "target_id": self.peer})
            return pending, 202
        if state is not DeliveryState.CONFIRMED:
            raise ValueError("JD write did not produce a receipt")

        body = payload.get("data")
        body = body if isinstance(body, Mapping) else {}
        inner = body.get("data")
        inner = inner if isinstance(inner, Mapping) else {}
        timestamp = body.get("timestamp") or inner.get("timestamp") or ""
        sequence = _confirmed_jd_sequence(body, inner, key)
        if fields is not None:
            if fields["kind"] == "face":
                payload = {}  # Do not expose raw sticker frames.
            payload.update(fields, target_id=self.peer)
            timestamp = timestamp or int(time.time() * 1000)
        else:
            # JD is archived from the product response. A legacy TIM history
            # insert here would create a second projection of this message.
            payload["history_mirror"] = None
            # Only the confirmed WS frame describes what was actually sent.
            payload["quote"] = jd_message_quote(inner.get("quote")) if body.get("ws_sent") is True else {}
        if sequence:
            payload["sequence"] = sequence
        if key or fields is not None:
            payload.update(msg_key=key, message_id=key)
        payload.update({
            "ok": True, "from": self.sender, "to": self.peer, "message": f"{label}已发送",
            "source": "jd_chat", "provider": "jd-chat", "client_message_id": self.client_id,
            "canonical_message_id": key, "timestamp": timestamp,
        })
        return payload, 200

    def _send_tim_text(
        self, text: str, quote: Mapping[str, Any], fallback: str,
        history_mirror: Callable[[], dict[str, Any]],
    ) -> SendReply:
        quote_cloud_data = encode_message_quote(quote)
        options = {"cloud_custom_data": quote_cloud_data} if quote_cloud_data else {}
        try:
            result = self.native.tim_rest.send_text(
                self.sender, self.peer, text, **options, idempotency_key=self.client_id,
            )
            state = tim_send_state(result)
            if state is DeliveryState.PENDING:
                return _pending_send(self.client_id, provider="tim-rest"), 202
            out = dict(result.to_dict())
        except Exception:
            return _pending_send(self.client_id, provider="tim-rest"), 202
        out.update({
            "ok": state is DeliveryState.CONFIRMED, "client_message_id": self.client_id,
            "from": self.sender, "to": self.peer,
        })
        if isinstance(result.data, Mapping):
            key = str(
                result.data.get("MsgKey") or result.data.get("msg_key")
                or result.data.get("MsgUID") or result.data.get("msg_uid") or ""
            ).strip()
            if key:
                out.update(msg_key=key, message_id=key)
        if state is DeliveryState.CONFIRMED:
            try:
                out["history_mirror"] = history_mirror()
            except Exception:
                pass  # The original write is already confirmed.
            out["message"] = "已发送"
            return out, 200
        if fallback:
            out.update(_migration_error(fallback, external_failed=True))
            return out, 409
        return out, 400
