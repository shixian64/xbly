"""Conservative interpretation of nested provider *write* acknowledgements.

Only inspect decision fields, never arbitrary business values such as a user's
nickname or signature. HTTP and endpoint-specific success checks are still
required. Ambiguous receipts must not authorise a login or a destructive retry.
"""
from __future__ import annotations

import json
from typing import Any


_REJECTION = (
    "失败", "错误", "无效", "过期", "未通过", "不通过", "未验证", "不正确", "不匹配",
    "失效", "拒绝", "未成功", "不成功", "未发送", "过于频繁", "不允许", "不可用",
    "invalid", "failed", "failure", "expired", "rejected", "denied", "incorrect",
)
_REVIEW = ("审核中", "待审核", "等待审核", "提交审核", "正在审核", "pending")


def receipt_issue(data: Any, *, otp: bool = False) -> str:
    """Return 'conflict', 'review' or ''. Empty does not itself prove success."""
    pending = False
    stack = [(data, 0)]
    for _ in range(64):
        if not stack:
            return "review" if pending else ""
        part, depth = stack.pop()
        if depth > 4 or part is False or part == 0 or isinstance(part, list):
            return "conflict"
        if isinstance(part, str):
            text = part.strip().lower()
            if text.startswith(("{", "[")):
                try:
                    stack.append((json.loads(part), depth + 1))
                except (ValueError, RecursionError):
                    return "conflict"
                continue
        elif isinstance(part, dict):
            if part.get("error") not in (None, "", "0", 0, False):
                return "conflict"
            if "code" in part and (otp or not depth or "token" not in part) and str(part["code"]) not in {"0", "200", ""}:
                return "conflict"
            # An account's real-name verification is not its SMS decision.
            flags = ("success", "ok", "verified") if otp else ("success", "ok")
            if any(str(part[k]).strip().lower() not in {"1", "true"} for k in flags if k in part):
                return "conflict"
            for key in ("result", "data", "json_obj", "json"):
                if (key == "json" and "json_obj" in part and isinstance(part.get(key), str)
                        and part[key].lstrip().startswith(("{", "["))):
                    continue  # ProtocolClient already decoded this JSON field.
                if key in part:
                    stack.append((part[key], depth + 1))
            for key in ("message", "msg", "reason", "info", "status"):
                if key == "status" and not otp and str(part.get(key)).isdecimal():
                    continue
                if isinstance(part.get(key), str) and part[key].strip():
                    stack.append((part[key], depth + 1))
            continue
        else:
            continue
        if text in {"false", "0", "error", "forbidden", "fail"} or any(word in text for word in _REJECTION):
            return "conflict"
        if any(word in text for word in _REVIEW):
            pending = True
    return "conflict"
