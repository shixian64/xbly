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
    pending = written = rejected = False
    data = payload.get("data")
    stack = [(payload, 0, False)]
    while stack:
        part, depth, control = stack.pop()
        if not isinstance(part, Mapping):
            continue
        if depth > 5:
            return DeliveryState.PENDING
        # Older adapters can expose a raw ACK despite claiming success or a
        # pre-write error. A contradictory receipt permits neither outcome.
        if part is not payload:
            for key in ("success", "ok"):
                if key in part:
                    flag = str(part[key]).strip().lower()
                    written = True
                    rejected |= flag in {"false", "0"}
                    pending |= flag not in {"true", "1", "false", "0"}
            rejected |= any(str(part.get(key) or "").strip().lower() in {"nack", "error"}
                            for key in ("type", "messageType", "message_type"))
        for key in ("delivery", "status", "code"):
            if part is payload and key != "delivery":
                continue  # Transport-level status is handled below.
            value = part.get(key)
            if value is None or value == "":
                continue
            state = str(value).strip().lower()
            if (key == "status" and state == "sent" and isinstance(data, Mapping)
                    and data.get("data") is part and data.get("ws_stage") == "connect"):
                continue  # The outgoing draft has status=SENT even before connect.
            written = True
            if state in {"rejected", "failed", "fail", "error", "nack"}:
                rejected = True
            elif state not in {"sent", "confirmed", "delivered", "success", "ok", "0", "200", "201"}:
                pending = True
        rejected |= any(str(part.get(key)).strip().lower() in {"true", "1"}
                        for key in ("delivery_rejected", "deliveryRejected"))
        pending |= any(str(part[key]).strip().lower() not in {"false", "0"}
                       for key in ("delivery_uncertain", "deliveryUncertain", "pending", "processing", "queued")
                       if key in part)
        # Top-level error is the adapter's own diagnostic on a failed
        # connection. It cannot veto a proven pre-write failure.
        if part is not payload or payload.get("ok") is True:
            pending |= part.get("error") not in (None, "", 0, "0", False)
        if part is not data or payload.get("ok") is True:
            pending |= any(str(part.get(key)).strip().lower() in {"true", "1"}
                           for key in ("delivery_not_sent", "deliveryNotSent"))
            pending |= any(str(part[key]).strip().lower() in {"false", "0"}
                           for key in ("ws_sent", "wsSent") if key in part)
        written |= any(str(part.get(key)).strip().lower() in {"true", "1"} for key in ("ws_sent", "wsSent"))
        written |= part.get("ack") is not None
        for key in ("data", "result", "payload", "ack", "content"):
            if key in part and (key != "content" or control):
                stack.append((part[key], depth + 1, control or key == "ack"))
    try:
        status = int(payload.get("status_code") or payload.get("status") or 0)
    except (TypeError, ValueError, OverflowError):
        return DeliveryState.PENDING
    if pending or status in (202, 408):
        return DeliveryState.PENDING
    if rejected and payload.get("ok") is True:
        return DeliveryState.PENDING
    if rejected or 400 <= status < 500:
        return DeliveryState.REJECTED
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
