"""Shared send semantics. Accepting a request is not confirmation of delivery."""

from __future__ import annotations

from collections.abc import Mapping
from enum import Enum
from typing import Any


MESSAGE_SEND_PATHS = frozenset({
    "/api/im/rest/send",
    "/api/im/flash/send",
    "/api/im/image/send",
    "/api/im/media/send",
    "/api/im/sticker/send",
})


class DeliveryState(Enum):
    NOT_SENT = "not_sent"  # Only this state permits another transport attempt.
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


def confirmed_send(status: int, payload: Mapping[str, Any]) -> bool:
    """Gate conversation, policy and archive effects on the same final result."""
    return (
        status == 200
        and payload.get("ok") is True
        and not payload.get("delivery_uncertain")
        and not payload.get("delivery_rejected")
        and payload.get("delivery") in (None, "sent", "delivered", "confirmed")
    )


def confirmed_send_peer(status: int, payload: Mapping[str, Any]) -> str:
    """Use the recipient validated by the handler, not another request alias."""
    if not confirmed_send(status, payload):
        return ""
    return str(payload.get("target_id") or payload.get("to") or "").strip()


def jd_send_state(payload: Mapping[str, Any]) -> DeliveryState:
    """Interpret send receipts, never the much looser JD read/list contract."""
    pending = written = False
    stack = [(payload, 0)]
    while stack:
        part, depth = stack.pop()
        if not isinstance(part, Mapping) or depth > 5:
            continue
        delivery = str(part.get("delivery") or part.get("status") or "").strip().lower()
        if part.get("delivery_rejected") is True or delivery in ("rejected", "failed", "fail", "error"):
            return DeliveryState.REJECTED
        pending |= delivery in ("pending", "unknown", "accepted", "processing") or any(
            str(part.get(key)).strip().lower() == "true" for key in ("delivery_uncertain", "deliveryUncertain")
        )
        # A legacy adapter may expose the control frame despite reporting
        # success on the outer envelope. Its own decisions take precedence.
        ack = part.get("ack")
        if isinstance(ack, Mapping):
            for row in (ack, ack.get("data"), ack.get("content")):
                if isinstance(row, Mapping):
                    pending |= any(str(row[k]).strip().lower() not in {"true", "1"}
                                   for k in ("success", "ok") if k in row)
        written |= any(str(part.get(key)).strip().lower() == "true" for key in ("ws_sent", "wsSent"))
        stack.extend((part[key], depth + 1) for key in ("data", "result", "payload", "ack") if key in part)
    try:
        status = int(payload.get("status_code") or payload.get("status") or 0)
    except (TypeError, ValueError, OverflowError):
        return DeliveryState.PENDING
    if pending or status in (202, 408):
        return DeliveryState.PENDING
    if 400 <= status < 500:
        return DeliveryState.REJECTED
    data = payload.get("data")
    if isinstance(data, Mapping) and (data.get("delivery_not_sent") is True or data.get("ws_sent") is False):
        # Never let arbitrary fields in a provider's HTTP response authorize
        # a second transport. Only the adapter's local pre-write errors count.
        if (
            payload.get("ok") is False
            and payload.get("success") is not True
            and not written
            and status in (-1, 0)
            and data.get("ack") is None
        ):
            return DeliveryState.NOT_SENT
        return DeliveryState.PENDING
    if (
        (status == 0 or 200 <= status < 300)
        and payload.get("ok", payload.get("success")) is True
        and payload.get("success") is not False
        and payload.get("delivery") in (None, "sent", "delivered", "confirmed")
    ):
        return DeliveryState.CONFIRMED
    return DeliveryState.PENDING


def tim_send_state(result: Any) -> DeliveryState:
    """Web and Agent must both stop on an indeterminate TIM mutation."""
    if result is None:
        return DeliveryState.PENDING
    data = getattr(result, "data", None)
    try:
        status = int(getattr(result, "status_code", 0) or getattr(result, "status", 0) or 0)
        code = int(getattr(result, "error_code", 0) or 0)
        if isinstance(data, Mapping) and not code:
            code = int(data.get("ErrorCode") or 0)
    except (TypeError, ValueError, OverflowError):
        return DeliveryState.PENDING
    if (
        getattr(result, "failure_kind", "") in ("connection", "timeout", "upstream")
        or status in (202, 408)
        or status < 0
        or 300 <= status < 400
        or status >= 500
        or code < 0
    ):
        return DeliveryState.PENDING
    if code or status >= 400:
        return DeliveryState.REJECTED
    if not isinstance(data, Mapping) or not data:
        return DeliveryState.PENDING
    action = str(data.get("ActionStatus") or "").strip().upper()
    if action in ("FAIL", "FAILED", "REJECTED", "ERROR"):
        return DeliveryState.REJECTED
    if action not in ("", "OK") or getattr(result, "ok", None) is not True:
        return DeliveryState.PENDING
    if action != "OK" and not any(data.get(key) for key in ("MsgKey", "msg_key", "MsgUID", "msg_uid")):
        return DeliveryState.PENDING
    return DeliveryState.CONFIRMED
