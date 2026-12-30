"""Shared validation for profile, privacy and SMS provider responses."""
from __future__ import annotations

from typing import Any


def write_issue(result: Any, *, otp: bool = False) -> str:
    """Ask the active provider to interpret its own nested response format."""
    inspect_receipt = getattr(result, "write_receipt_issue", None)
    if callable(inspect_receipt):
        return inspect_receipt(otp=otp)
    # Do not assume that an unknown provider's nested reply is a confirmation.
    if isinstance(result.data, dict) and result.data.keys() & {"result", "data", "json", "json_obj"}:
        return "conflict"
    return ""


def gateway_unknown(result: Any) -> bool:
    status, code = int(result.status or 0), str(result.code or "")
    return (status <= 0 or status == 408 or status >= 500 or 300 <= status < 400
            or code == "408" or (len(code) == 3 and code.isdecimal() and code.startswith("5")))


def confirmed_unreferenced(result: Any) -> bool:
    """Only a terminal, unambiguous provider refusal can release uploaded objects.

    Natural-language diagnostics (including advice about a *future* rejection)
    are not a deletion capability. A nested envelope can carry a second decision.
    """
    if gateway_unknown(result):
        return False
    obj = result.data if isinstance(result.data, dict) else {}
    if obj.keys() & {"result", "data", "json", "json_obj"}:
        return False
    if any(str(obj.get(k, "")).lower() in {"true", "1"} for k in ("success", "ok", "submitted")):
        return False
    notes = " ".join([str(result.message or ""), *(str(obj.get(k, "")) for k in (
        "message", "msg", "info", "reason", "status",
    ))]).lower()
    if any(marker in notes for marker in ("审核", "成功", "受理", "已提交", "pending", "success")):
        return False
    return ((result.status in {400, 401, 403, 413, 422, 429} and str(result.code or "") not in {"0", "200"})
            or str(result.code) in {"400", "401", "403", "413", "422", "429", "700"})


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
