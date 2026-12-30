"""Browser entry for the APK's combined SMS sign-in / sign-up flow.

The provider, not a local phone lookup, decides whether the number is new.
Successful SMS verification does not replace the Web invitation check.
"""
from __future__ import annotations

import re
from typing import Any, Mapping

from .account_response import provider_declined, write_issue


SMS_ROUTES = frozenset({"/api/auth/sms-send", "/api/auth/sms-login"})


def input_error(path: str, data: Mapping[str, Any]) -> str:
    if path not in SMS_ROUTES:
        return ""
    phone = data.get("phone")
    if not isinstance(phone, str) or not re.fullmatch(r"[0-9]{6,18}", phone.strip()):
        return "请输入有效手机号"
    if data.get("accept_terms") is not True:
        return "请先阅读并同意用户协议和隐私政策"
    if path == "/api/auth/sms-login":
        code = data.get("code")
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{4,8}", code.strip()):
            return "请输入 4 至 8 位短信验证码"
    return ""


def send_response(result: Any) -> tuple[dict[str, Any], int]:
    """Only an explicit provider acknowledgement confirms a send request.

    Some successful requests return HTTP 200 with no body. Never resend, echo
    an upstream payload, or make the user wait for a second SMS to sign in.
    """
    status = result.status
    code = str(result.code or "")
    if status == 429 or code == "429":
        return {"ok": False, "error": "验证码请求过于频繁，请稍后再试"}, 429
    if status in (408, 500, 502, 503, 504) or code in {"408", "500", "502", "503", "504"}:
        return pending_sms()
    if status == 200:
        if result.kind == "empty" or result.raw.strip() == "":
            return pending_sms()
        obj = result.data if isinstance(result.data, dict) else {}
        decisions = (obj, obj.get("json_obj"), obj.get("data"))
        message = " ".join([str(result.message or "")] + [
            str(part.get(key) or "") for part in decisions if isinstance(part, dict) for key in ("message", "msg")
        ])
        if (any(provider_declined(part) for part in decisions) or result.data is False or any(
            marker in message for marker in ("失败", "非正常", "过于频繁", "无效", "未发送", "错误", "不成功")
        )):
            return {"ok": False, "error": "验证码请求未通过，请检查手机号后再试"}, 400
        issue = write_issue(result, otp=True)
        if issue == "conflict":
            return {"ok": False, "error": "短信服务未确认发送，请稍后再试"}, 400
        if issue:
            return pending_sms()
        if result.ok and (
            code == "200" or result.data is True
            or result.raw.strip().rstrip("。！!") in {"发送成功", "验证码发送成功", "短信发送成功", "ok", "success"}
        ):
            return {"ok": True, "sent": True}, 200
        if result.ok:
            return pending_sms()
        return {"ok": False, "error": "验证码请求未通过，请检查手机号后再试"}, 400
    if status < 0 or status in (202, 204):
        return pending_sms()
    return {"ok": False, "error": "短信服务暂不可用，请稍后再试"}, 503


def pending_sms() -> tuple[dict[str, Any], int]:
    return {
        "ok": False, "pending": True, "retryable": False,
        "message": "发送结果待确认，收到验证码后可直接填写。",
    }, 202
