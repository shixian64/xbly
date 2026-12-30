"""Withdrawal-only contract. A network error is not a rejection."""
from __future__ import annotations

import re
import uuid
from typing import Any, Mapping

from .account_response import gateway_unknown, provider_declined, write_issue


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


def _decision(result: Any) -> str:
    if gateway_unknown(result):
        return "unknown"
    obj = result.data if isinstance(result.data, dict) else {}
    note = str(result.message or obj.get("msg") or "").strip().rstrip("。！!")
    accepted = note in {"成功", "提交成功", "申请成功", "提现成功", "提现申请已提交", "提现申请成功"}
    declined = (result.status in {400, 401, 403, 422, 429} or str(result.code) in {"400", "401", "403", "422", "429", "700"}
                or result.data is False or note in {"提现失败", "余额不足", "未实名", "提交失败"})
    positive = result.data is True or any(str(obj.get(k)).lower() in {"true", "1"} for k in ("success", "ok"))
    if declined or provider_declined(result.data):
        if positive or accepted or obj.keys() & {"result", "data", "json_obj", "json"}:
            return "unknown"
        if declined or any(k in obj for k in ("success", "ok")):
            return "rejected"
        return "unknown"
    if result.status == 200 and result.ok and not write_issue(result) and (accepted or (positive and not note)):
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
