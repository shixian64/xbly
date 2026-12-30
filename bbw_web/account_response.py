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
