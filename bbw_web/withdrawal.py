"""Withdrawal-only contract. A network error is not a rejection."""
from __future__ import annotations

import re
import uuid
from typing import Any, Mapping

from .account_response import gateway_unknown, interim_flags, provider_declined, write_issue


def normalize(data: Mapping[str, Any]) -> dict[str, str]:
    account = str(data.get("alipay") or data.get("alilogonid") or "").strip()
    name = str(data.get("name") or data.get("aliname") or "").strip()
    value = data.get("amount", data.get("transamount"))
    if not account or not name:
        raise ValueError("支付宝账号和真实姓名不能为空")
    # Keep JSON floats out of this boundary: their original precision is lost.
    match = re.fullmatch(r"([0-9]+)(?:\.([0-9]{1,2}))?", str(value).strip()) if isinstance(value, (str, int)) else None
    if match:
        units = match[1].lstrip("0") or "0"
        fraction = (match[2] or "").ljust(2, "0")
        if len(units) <= 14 and 0 < int(units + fraction) <= 2**53 - 1:
            return {"alipay": account, "name": name, "amount": f"{units}.{fraction}"}
    raise ValueError("请填写有效的正数金额，最多保留两位小数")


_REJECT_STATUS = {400, 401, 403, 422, 429}
_REJECT_CODE = {str(status) for status in _REJECT_STATUS} | {"700"}
_ACCEPT_NOTES = {"成功", "提交成功", "申请成功", "提现成功", "提现申请已提交", "提现申请成功"}
_REJECT_NOTES = {"提现失败", "余额不足", "未实名", "提交失败"}
_ENVELOPES = ("result", "data", "json_obj", "json")


def _conflicting_status(obj: dict[str, Any], *, accepting: bool, depth: int = 0) -> bool:
    # Generic account responses also contain unrelated numeric profile
    # statuses. Only a withdrawal may apply this narrow status allowlist.
    if depth > 4 or interim_flags(obj):
        return True
    expected_notes = _ACCEPT_NOTES if accepting else _REJECT_NOTES
    if obj.get("error") not in (None, "", "0", 0, False) and (
        accepting or str(obj["error"]).strip() not in _REJECT_CODE | _REJECT_NOTES
    ):
        return True
    if any(str(obj[key]).strip().rstrip("。！!") not in expected_notes
           for key in ("message", "msg", "info", "reason") if obj.get(key)):
        return True
    statuses = ({"0", "200", "ok", "success", "succeeded", "accepted"} if accepting else
                {"fail", "failed", "error", "rejected", "denied"})
    if "status" in obj and str(obj["status"]).strip().lower() not in statuses:
        return True
    flags = {"1", "true"} if accepting else {"0", "false"}
    if any(str(obj[key]).strip().lower() not in flags for key in ("accepted", "submitted") if key in obj):
        return True
    for key in _ENVELOPES:
        if key not in obj:
            continue
        nested = obj[key]
        if isinstance(nested, dict):
            if _conflicting_status(nested, accepting=accepting, depth=depth + 1):
                return True
        elif isinstance(nested, str):
            if key == "json" and isinstance(obj.get("json_obj"), dict) and nested.lstrip().startswith("{"):
                continue  # ProtocolClient already decoded this object.
            if nested.strip().rstrip("。！!").lower() not in expected_notes | flags | statuses:
                return True
        elif str(nested).lower() not in flags:
            return True
    return False


def _decision(result: Any) -> str:
    # A false flag on an accepted-for-processing request is not a final
    # refusal. In particular, never complete the reservation for HTTP 202.
    code = str(result.code or "").strip()
    if (gateway_unknown(result) or result.status not in {200, *_REJECT_STATUS}
            or code not in {"", "0", "200", "FALSE_RESPONSE", *_REJECT_CODE}):
        return "unknown"
    obj = result.data if isinstance(result.data, dict) else {}
    flags = {str(obj[key]).strip().lower() for key in ("success", "ok") if key in obj}
    if flags - {"true", "1", "false", "0"}:
        return "unknown"
    # Do not let a successful transport outweigh an unknown diagnostic.
    notes = {str(value).strip().rstrip("。！!") for value in (
        result.message, *(obj.get(key) for key in ("message", "msg", "info", "reason")),
    ) if value and str(value).strip()}
    if result.data is False:
        notes.discard("service returned false")  # ProtocolClient's synthetic diagnostic.
    if notes - _ACCEPT_NOTES - _REJECT_NOTES:
        return "unknown"
    positive = result.data is True or bool(flags & {"true", "1"} or notes & _ACCEPT_NOTES)
    declined = (result.status in _REJECT_STATUS or code in _REJECT_CODE or result.data is False
                or bool(flags & {"false", "0"} or notes & _REJECT_NOTES))
    if _conflicting_status(obj, accepting=positive):
        return "unknown"
    if declined or provider_declined(result.data):
        if positive or code in ("0", "200") or not obj.keys().isdisjoint(_ENVELOPES):
            return "unknown"
        return "rejected" if declined else "unknown"
    if positive and result.status == 200 and result.ok and not write_issue(result):
        return "accepted"
    return "unknown"


def unknown():
    return {"ok": False, "outcome": "unknown", "retryable": False,
            "error": "暂时无法确认结果，请先核对账户记录，不要重复提交。"}, 202


def blocked(journal: Any) -> bool:
    try:
        return journal.pending_withdrawal()
    except Exception:
        return True


def submit(app: Any, journal: Any, values: dict[str, str], client_id: str):
    try:
        request_id = uuid.UUID(client_id) if client_id else uuid.uuid4()
    except ValueError:
        return {"ok": False, "error": "请重新核对提现信息", "outcome": "not_submitted"}, 400

    try:
        if not journal.reserve(request_id, "withdrawal"):
            if blocked(journal):
                return unknown()
            return {"ok": False, "code": "DUPLICATE_REQUEST", "outcome": "duplicate", "retryable": False,
                    "error": "该申请已处理，请先核对记录，勿重复提交"}, 409
    except Exception:
        # The reservation may have committed; re-read it before another attempt.
        return unknown()

    try:
        result = app.economy.withdraw(values["alipay"], values["name"], values["amount"], authid=app.session.uid)
        state = _decision(result)
        if state == "unknown" or not journal.complete(request_id, "withdrawal", state):
            return unknown()
    except Exception:
        # Do not log provider exceptions: they may include payment parameters.
        return unknown()
    if state == "rejected":
        return {"ok": False, "outcome": "rejected", "retryable": False, "error": "提现申请未被接受，请核对信息"}, 409
    return {"ok": True, "outcome": "accepted"}, 200
