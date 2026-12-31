"""Shared validation for profile, privacy and SMS provider responses."""
from __future__ import annotations

from typing import Any


def write_issue(result: Any, *, otp: bool = False) -> str:
    """Ask the active provider to interpret its own nested response format."""
    inspect_receipt = getattr(result, "write_receipt_issue", None)
    if callable(inspect_receipt):
        return inspect_receipt(otp=otp)
    # Do not assume that an unknown provider's nested reply is a confirmation.
    data = getattr(result, "data", None)
    if isinstance(data, dict) and data.keys() & {"result", "data", "json", "json_obj"}:
        return "conflict"
    return ""


def gateway_unknown(result: Any) -> bool:
    try:
        status = int(getattr(result, "status", 0) or 0)
    except (TypeError, ValueError, OverflowError):
        return True
    code = str(getattr(result, "code", "") or "").strip()
    return (status <= 0 or status in (202, 408) or status >= 500 or 300 <= status < 400
            or code in {"202", "408"} or (len(code) == 3 and code.isdecimal() and code.startswith("5")))


def interim_flags(obj: dict[str, Any]) -> bool:
    """An explicitly pending, or malformed, control flag vetoes a final decision."""
    return any(str(obj[key]).strip().lower() not in {"false", "0"}
               for key in ("pending", "processing", "queued") if key in obj)


def confirmed_unreferenced(result: Any) -> bool:
    """Only a terminal, unambiguous provider refusal can release uploaded objects.

    Natural-language diagnostics (including advice about a *future* rejection)
    are not a deletion capability. A nested envelope can carry a second decision.
    """
    if gateway_unknown(result) or result.status not in {200, 400, 401, 403, 413, 422, 429}:
        return False
    data = getattr(result, "data", None)
    # An error status plus an opaque value (including an HTTP error page,
    # a JSON string or an array) is not a structured refusal.
    if data is not False and not isinstance(data, dict):
        return False
    obj = data if isinstance(data, dict) else {}
    if obj.keys() & {"result", "data", "json", "json_obj"}:
        return False
    # The object key might already be in use even when an outer code
    # indicates failure. Unknown flag values are not a deletion capability.
    flags = ("success", "ok", "submitted", "accepted")
    if interim_flags(obj) or any(str(obj[k]).strip().lower() not in {"false", "0"} for k in flags if k in obj):
        return False
    if "status" in obj and str(obj["status"]).strip().lower() not in {
        "rejected", "declined", "failed", "fail", "denied", "error", "400", "401", "403", "413", "422", "429", "700",
    }:
        return False
    # Allow only known terminal diagnostics. Free text, pending markers or
    # another code in "error" cannot authorise an irreversible deletion.
    refusals = {
        "不允许发布", "禁止发布", "发布失败", "提交失败", "申请失败", "未实名", "过于频繁",
        "rejected", "declined", "failed", "denied", "forbidden", "service returned false",
    }
    notes = [getattr(result, "message", ""), *(obj.get(k) for k in ("message", "msg", "info", "reason"))]
    if any(str(note).strip().rstrip("!！。").lower() not in refusals for note in notes if note):
        return False
    if obj.get("error") not in (None, "", "0", 0, False) and str(obj["error"]).strip().lower() not in (
        refusals | {"400", "401", "403", "413", "422", "429", "700"}
    ):
        return False
    code = str(getattr(result, "code", "") or "")
    return code in {"400", "401", "403", "413", "422", "429", "700"} or (
        result.status in {400, 401, 403, 413, 422, 429} and code in {"", "FALSE_RESPONSE"}
        and (data is False or any(k in obj for k in flags))
    )


def provider_declined(data: Any) -> bool:
    """Some account APIs return a negative decision inside a 200 envelope."""
    if data is False:
        return True
    if not isinstance(data, dict):
        return False
    return (
        data.get("error") not in (None, "", "0", 0, False)
        or any(str(data[key]).strip().lower() not in {"true", "1"}
               for key in ("ok", "success") if key in data)
        or ("code" in data and str(data["code"]) not in {"0", "200", ""})
    )


def publish_verdict(result: Any) -> str:
    # Publishing is moderated. Acceptance never proves that a post is live.
    if gateway_unknown(result):
        return "unknown"
    status, code = result.status, str(getattr(result, "code", "") or "")
    if status in {400, 401, 403, 413, 422, 429} or code in {"400", "401", "403", "413", "422", "429", "700"}:
        return "declined" if confirmed_unreferenced(result) else "unknown"
    if status != 200:
        return "unknown"
    data = getattr(result, "data", None)
    obj = data if isinstance(data, dict) else {}
    message = str(getattr(result, "message", "") or obj.get("msg") or (
        data if isinstance(data, str) else ""
    ) or "").strip().rstrip("!！。")
    if (any(t in message for t in ("审核中", "待审核", "提交审核", "等待审核"))
            and write_issue(result) == "conflict"):
        return "unknown"
    if (data is False or any(t in message for t in (
            "失败", "不成功", "不允许", "未实名", "违规", "敏感", "禁止发布", "过于频繁",
    )) or (provider_declined(obj) and code in {"", "0", "200"})):
        return "declined"
    if write_issue(result) == "conflict":
        return "unknown"
    if getattr(result, "ok", False) and not provider_declined(obj) and (
        data is True or (code == "200" and not message)
        or message in {"成功", "发布成功", "发表成功", "提交成功", "已提交审核", "审核中",
                       "发布成功，等待审核", "已提交审核，请稍等", "等待审核", "待审核"}
    ):
        return "review"
    return "unknown"
