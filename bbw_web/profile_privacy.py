"""Read, change once, then verify the original app's privacy switches."""
from __future__ import annotations

import time
from typing import Any, Mapping

import httpx

from .account_response import provider_declined
from .profile_service import Reply, account_row, fail, uncertain

# PrivateSettingActivity uses two families of endpoints. 'friend' accepts
# a position; the other server operations are toggles, not boolean setters.
PRIVATE_TYPES = {
    "allowfriend": "friend",
    "allowgroup": "group",
    "allowstatus": "status",
    "allowlocation": "location",
    "allowsvip": "svip",
}
VISIBILITY = frozenset({"hide_look_follow", "hide_look_fans", "hide_saw_me", "hide_online"})
MEMBER_ONLY = VISIBILITY | {"allowlocation"}
ACCOUNT_FLAGS = frozenset({"noti_content_hide", "album_anonymity"})


def _member(session: Any) -> bool:
    for field in ("vip", "svip"):
        expiry = str(getattr(session, field, "") or "")
        if expiry.isascii() and expiry.isdigit() and len(expiry) <= 10 and int(expiry) > time.time():
            return True
    return False


def _valid(name: str, value: Any) -> bool:
    allowed = ("0", "1", "2", "3") if name == "allowfriend" else ("0", "1")
    return type(value) in (int, str) and str(value) in allowed


def _flags(app: Any) -> dict[str, str]:
    row = account_row(app)
    return {k: str(row[k]) for k in ACCOUNT_FLAGS if _valid(k, row.get(k))}


def _read_group(app: Any, *, visibility: bool) -> dict[str, str]:
    uid = str(app.session.uid)
    try:
        result = app.profile.get_visibility() if visibility else app.profile.get_privacy()
    except httpx.HTTPError:
        return {}
    if not result.ok or result.status != 200 or not isinstance(result.data, dict) or uid != str(app.session.uid):
        return {}
    body = result.data
    names = VISIBILITY if visibility else PRIVATE_TYPES.keys()
    for row in (body, body.get("json_obj"), body.get("data")):
        if not isinstance(row, dict):
            continue
        if any(str(row[k]) != uid for k in ("userid", "userID", "userId", "uid", "user_id")
               if row.get(k) not in (None, "")):
            return {}
        if provider_declined(row):
            return {}
        if not names.isdisjoint(row):
            return {k: str(row[k]) for k in names if _valid(k, row.get(k))}
    return {}


def snapshot(user: Any) -> Reply:
    private = _read_group(user.app, visibility=False)
    visibility = _read_group(user.app, visibility=True)
    flags = _flags(user.app)
    if not (private or visibility or flags):
        return fail("隐私设置暂时无法读取，请稍后重试", 503, "PRIVACY_UNAVAILABLE")
    locked = [] if _member(user.app.session) else sorted(MEMBER_ONLY)
    return {
        "ok": True, "settings": {**private, **visibility, **flags}, "locked": locked,
        "partial": not (PRIVATE_TYPES.keys() <= private.keys() and VISIBILITY <= visibility.keys()),
    }, 200


def update(user: Any, data: Mapping[str, Any]) -> Reply:
    name = str(data.get("field") or "")
    visibility = name in VISIBILITY
    if not visibility and name not in PRIVATE_TYPES and name not in ACCOUNT_FLAGS:
        return fail("不支持的隐私设置")
    requested, previous = data.get("value"), data.get("previous")
    if not _valid(name, requested) or not _valid(name, previous):
        return fail("请先刷新隐私设置")
    if name in MEMBER_ONLY and not _member(user.app.session):
        return fail("此项需要有效的会员权限", 403, "MEMBERSHIP_REQUIRED")

    # The Web request holds an account-scoped decision lock (including
    # across multiple devices). Never toggle on a stale/missing value.
    def read():
        if name in ACCOUNT_FLAGS:
            return _flags(user.app).get(name)
        return _read_group(user.app, visibility=visibility).get(name)

    current = read()
    if current is None:
        return fail("暂未读到当前设置，没有提交修改", 503, "PRIVACY_UNAVAILABLE")
    if current == str(requested):
        return {"ok": True, "field": name, "value": current, "unchanged": True}, 200
    if current != str(previous):
        return fail("设置已在别处更改，请刷新后再试", 409, "PRIVACY_CHANGED")
    try:
        if name == "noti_content_hide":
            result = user.app.profile.set_notification_privacy(str(requested))
        elif name == "album_anonymity":
            result = user.app.profile.set_album_anonymity(str(requested))
        elif visibility:
            result = user.app.profile.toggle_visibility(name)
        else:
            params = {"type": PRIVATE_TYPES[name]}
            if name == "allowfriend":
                params["position"] = str(requested)
            result = user.app.profile.set_privacy(**params)
    except httpx.HTTPError:
        # Only ever read after an ambiguous response; a retry could undo it.
        result = None
    actual = read()
    if actual == str(requested):
        return {"ok": True, "field": name, "value": actual}, 200
    if result is not None and (result.status in (400, 401, 403) or result.code in {"400", "403", "700"}):
        return fail("账号服务未允许此项修改", 409, "PRIVACY_REJECTED")
    return uncertain("修改结果暂未确认，请刷新隐私设置核对")
