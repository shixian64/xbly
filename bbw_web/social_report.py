"""Submit a deliberate, account-bound report. Never mirror it to the public feed."""
from __future__ import annotations

import re
from typing import Any, Mapping

import httpx

from . import profile_images
from .account_response import provider_declined, write_issue
from .flash_photo import UploadPart

PATH = "/api/social/report"
PATHS = frozenset({PATH, "/api/report"})
MAX_BYTES = 16 * 1024 * 1024
UPLOAD = ("举报材料", MAX_BYTES + 64 * 1024, 9)
FIELDS = frozenset({"type", "itemid", "reason", "category", "scene"})
_LEGACY_FIELDS = {
    "target_type": "type", "targetType": "type",
    "target_id": "itemid", "targetId": "itemid",
    "reason_text": "reason",
}
SCENES = frozenset({"聊天", "好友申请", "头像"})
CATEGORIES = frozenset({"恶意辱骂", "血腥暴力", "造谣传谣", "侮辱国家", "淫秽色情", "垃圾广告", "其它"})
INVALID = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\u202a-\u202e\u2066-\u2069]")
ID = re.compile(r"[1-9][0-9]{0,127}")
Reply = tuple[dict[str, Any], int]


def _invalid(message: str, status: int = 400) -> Reply:
    return {"ok": False, "error": message, "outcome": "not_submitted"}, status


def _unknown() -> Reply:
    return {"ok": False, "pending": True, "retryable": False, "outcome": "unknown",
            "error": "暂未确认举报结果，请勿重复提交"}, 202


def _receipt(result: Any) -> Reply:
    # The APK shows success on dispatch. The Web waits for a positive receipt.
    if result.status != 200:
        if result.status in {400, 401, 403, 404, 413, 422, 429}:
            return _invalid("举报未被受理，请核对内容或稍后再试", 422)
        return _unknown()
    obj = result.data if isinstance(result.data, dict) else {}
    message = str(result.message or obj.get("msg") or "").strip().rstrip("。!！")
    if provider_declined(result.data) or message in {"举报失败", "提交失败", "失败", "未通过", "拒绝"}:
        return _invalid("举报未被受理，请核对内容", 422)
    if not result.ok or write_issue(result) == "conflict":
        return _unknown()
    if (result.data is True or message in {"成功", "举报成功", "提交成功", "已提交", "已提交审核", "待审核", "审核中"}
            or (not message and (obj.get("success") is True or obj.get("ok") is True or str(result.code) == "200"))):
        return {"ok": True, "outcome": "submitted"}, 200
    return _unknown()


def submit(user: Any, data: Mapping[str, Any], files: list[UploadPart]) -> Reply:
    if not isinstance(data, Mapping):
        return _invalid("举报内容格式不正确")
    # Older Web clients used the aliases below. Never let two competing
    # target fields silently choose a different person or post.
    fields = {_LEGACY_FIELDS.get(key, key): value for key, value in data.items()}
    if len(fields) != len(data) or set(fields) - FIELDS:
        return _invalid("请使用唯一的举报对象和说明")
    data = fields
    if any(not isinstance(value, str) for key, value in data.items() if key != "itemid"):
        return _invalid("举报内容格式不正确")
    app = user.app
    owner = str(app.session.uid or "")
    target = str(data.get("itemid") or "").strip()
    kind, scene = data.get("type"), data.get("scene", "")
    if not ID.fullmatch(owner) or not ID.fullmatch(target) or kind not in {"user", "post"}:
        return _invalid("请核对举报对象和编号")
    if kind == "user" and target in {"1", owner}:
        return _invalid("请选择其他用户")
    # Only these v162 user-scoped scenes have a verified target semantic.
    # A feed post ID is not an account ID. Keep generic reports text-only.
    if (scene and (kind != "user" or scene not in SCENES)) or (files and not scene):
        return _invalid("当前举报对象不支持这些材料")
    category, text = data.get("category", ""), data.get("reason", "").strip()
    if category and category not in CATEGORIES:
        return _invalid("请选择有效的举报原因")
    if not text and category in {"", "其它"}:
        return _invalid("请说明需要核实的情况")
    if len(text) > 120 or INVALID.search(text):
        return _invalid("请使用不超过 120 字的文字说明")
    reason = "：".join(part for part in (category, text) if part)
    if len(files) > UPLOAD[2] or sum(len(f.data) for f in files) > MAX_BYTES:
        return _invalid("最多 9 张图片，合计不超过 16 MB", 413)
    try:
        evidence = [profile_images.prepare_jpeg(f, portrait=False) for f in files]
    except profile_images.ImageInputError as exc:
        return _invalid(str(exc), exc.status)
    if sum(map(len, evidence)) > MAX_BYTES:
        return _invalid("处理后图片过大，请减少数量", 413)
    if owner != str(app.session.uid or ""):
        return _invalid("账号已变更，请重新打开举报页", 409)
    try:
        result = (app.social.report_with_evidence(scene, target, reason, evidence)
                  if scene else app.social.report(kind, target, reason))
    except (TimeoutError, OSError, httpx.HTTPError):
        return _unknown()
    return _receipt(result)
