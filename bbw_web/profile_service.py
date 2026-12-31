"""APK-backed account editing. No shadow profile and no client-supplied owner."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
import time
from typing import Any, Mapping
from urllib.parse import urlsplit

import httpx

from .account_response import provider_declined, write_issue
from . import normalize as N
from .flash_photo import UploadPart
from .profile_images import ImageInputError, prepare_jpeg

Reply = tuple[dict[str, Any], int]
# Keep old Web field names at the HTTP boundary for already-open tabs.
FIELDS = {
    "昵称设置": "nickname", "签名设置": "signature", "地区设置": "city",
    "性别设置": "gender", "年龄设置": "age", "属性设置": "property",
}
ALIASES = {"个性签名设置": "签名设置", "城市设置": "地区设置"}
GENDER = {"男": "男", "女": "女", "male": "男", "female": "女"}
SUCCESS = {"设置成功", "修改成功", "保存成功", "更新成功", "成功", "true", "ok", "success"}
PENDING = ("审核中", "待审核", "等待审核", "提交审核", "正在审核")
FAILURES = {
    "未实名": "请先在小贝乐园 App 完成实名认证，再修改资料",
    "实名认证": "请先在小贝乐园 App 完成实名认证，再修改资料",
    "不可修改性别": "已实名账号不能修改性别，如需更正请联系客服",
    "改名卡不足": "暂时没有改名次数，请在可修改时再试",
    "属性卡不足": "暂时没有属性修改次数",
    "昵称已被使用": "这个昵称暂时不可用，请换一个",
    "昵称已存在": "这个昵称暂时不可用，请换一个",
    "昵称已被占用": "这个昵称暂时不可用，请换一个",
    "违规": "内容未通过审核，请修改后再试",
    "敏感": "内容未通过审核，请修改后再试",
    "频繁": "修改过于频繁，请稍后再试",
    "登录失效": "原账号登录已失效，请重新登录",
    "不成功": "资料未能保存，请检查后再试",
    "失败": "资料未能保存，请检查后再试",
}


def fail(message: str, status: int = 400, code: str = "PROFILE_INVALID") -> Reply:
    return {"ok": False, "error": message, "code": code, "retryable": False}, status


def uncertain(message: str = "暂未收到修改结果，请刷新资料核对，不要重复提交") -> Reply:
    return {"ok": False, "pending": True, "error": message,
            "code": "PROFILE_PENDING", "retryable": False}, 202


@lru_cache(maxsize=1)
def regions() -> dict[str, list[str]]:
    return json.loads(Path(__file__).with_name("profile_regions.json").read_text("utf-8"))


def region_name(value: str) -> str:
    """Return the exact province-city spelling used by the v162 picker."""
    parts = re.split(r"\s*[-/－—·]\s*|\s+", value)
    matches = []
    for province, cities in regions().items():
        for city in cities:
            full = f"{province}-{city}"
            if value == full:
                return full
            if ((len(parts) == 1 and value in {city, city + "市"})
                    or (len(parts) == 2 and parts[0].rstrip("省市") == province.rstrip("省市")
                        and parts[1] in {city, city + "市"})):
                matches.append(full)
    if len(matches) != 1:
        raise ValueError("请从列表选择省份和城市，例如“浙江-杭州”")
    return matches[0]


def clean_value(title: str, raw: Any, *, verified: bool) -> str:
    if title not in FIELDS:
        raise ValueError("不支持修改这项资料")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("内容不能为空")
    value = raw.strip()
    if len(value) > 64 or re.search(r"[\x00-\x09\x0b-\x1f\x7f\ud800-\udfff]", value):
        raise ValueError("请检查输入长度和格式")
    if title != "签名设置" and "\n" in value:
        raise ValueError("此项不能换行")
    # Android String.length and HTML maxlength both count UTF-16 units.
    units = len(value.encode("utf-16-le")) // 2
    if title == "昵称设置" and units > 10:
        raise ValueError("昵称最多 10 个字")
    if title == "签名设置" and units > 30:
        raise ValueError("签名最多 30 个字")
    if title == "年龄设置" and not (re.fullmatch(r"[0-9]{2}", value) and 18 <= int(value) <= 50):
        raise ValueError("请选择 18 至 50 岁之间的年龄")
    if title == "性别设置":
        if verified:
            raise ValueError("已实名账号不能修改性别，如需更正请联系客服")
        if value not in GENDER:
            raise ValueError("请选择性别")
        return GENDER[value]
    if title == "属性设置" and value not in {"Z", "B", "双"}:
        raise ValueError("请选择有效的属性")
    if title == "地区设置":
        return region_name(value)
    return value


def _records(value: Any, depth: int = 0, *, expected_uid: str = ""):
    if depth > 4:
        return
    if isinstance(value, str) and value.strip().startswith(("{", "[")):
        try:
            value = json.loads(value)
        except (ValueError, RecursionError):
            return
    if isinstance(value, dict):
        if provider_declined(value) or (expected_uid and _record_ids(value) - {expected_uid}):
            return
        yield value
        for key in ("user", "userInfoList", "userInfo", "userinfo", "json_obj", "data", "list", "items"):
            yield from _records(value.get(key), depth + 1, expected_uid=expected_uid)
    elif isinstance(value, list):
        for item in value[:100]:
            yield from _records(item, depth + 1, expected_uid=expected_uid)


def _record_ids(row: dict) -> set[str]:
    return {str(row[k]).strip() for k in ("id", "uid", "userId", "userID", "userid", "user_id", "myid")
            if row.get(k) not in (None, "")}


def own_record(result: Any, uid: str) -> dict | None:
    if not result.ok or result.status != 200 or not uid or uid == "0":
        return None
    for row in _records(result.data, expected_uid=uid):
        if _record_ids(row) == {uid} and any(k in row for k in (
            "nickname", "portrait", "avatar", "userNickName", "signature", "description", "age", "region",
            "gender", "userPortrait", "city", "property", "headimg", "head_img", "sex",
            "album_anonymity", "noti_content_hide", "audio", "friendsremark",
        )):
            # Normalizers also understand nested user wrappers. Once a row has
            # been matched, never let another embedded identity override it.
            return {k: v for k, v in row.items() if k not in (
                "user", "userInfoList", "userInfo", "userinfo", "json_obj", "data", "list", "items",
            )}
    return None


def portrait_url(raw: Any) -> str:
    if not isinstance(raw, str) or len(raw) > 2048:
        return ""
    raw = raw.strip()
    if not raw or re.search(r'[\s\\<>"\x00-\x1f]', raw):
        return ""
    if not re.match(r"^(?:https?://|/|images/|attachment/|upload[s]?/)", raw, re.I):
        return ""
    try:
        url = N.resolve_media_url(raw)
        parsed = urlsplit(url)
    except ValueError:
        return ""
    if parsed.scheme != "https" or parsed.netloc.lower() != urlsplit(N.MEDIA_BASE).netloc:
        return ""
    if not parsed.path.strip("/") or ".." in parsed.path.split("/"):
        return ""
    return url


def audio_url(value: str) -> str:
    if not isinstance(value, str) or len(value) > 2048:
        return ""
    try:
        url = N.resolve_media_url(value)
        parsed = urlsplit(url)
    except ValueError:
        return ""
    if (parsed.scheme != "https" or parsed.netloc.lower() != urlsplit(N.MEDIA_BASE).netloc
            or not parsed.path.startswith("/audio/") or ".." in parsed.path or "%2e" in parsed.path.lower()
            or re.search(r'[\s\\<>"\x00-\x1f]', value)):
        return ""
    return url


def _display(row: dict, *names: str) -> str:
    for key in names:
        value = row.get(key)
        if isinstance(value, (str, int)) and str(value).strip().lower() not in ("", "null", "none", "0", "undefined"):
            return str(value).strip()[:500]
    return ""


def _profile_value(row: dict, field: str) -> str:
    names = _FIELD_SOURCES[field]
    if field in {"nickname", "signature"}:
        # Unlike media paths, "0" and "null" are valid literal free text.
        # An explicit clear on the primary field wins over stale aliases.
        value = next((row[k] for k in names if k in row), None)
        return str(value).strip()[:500] if type(value) in (str, int) else ""
    return _display(row, *names)


def account_row(app: Any) -> dict:
    """Bounded secondary read for a setting or an approved introduction."""
    uid = str(app.session.uid)
    try:
        result = app.profile.get_me(timeout=7)
    except httpx.HTTPError:
        return {}
    return (own_record(result, uid) or {}) if str(app.session.uid) == uid else {}


def likes(user: Any, params: Mapping[str, list[str]]) -> Reply:
    """Account-only, read-only interest list. A like never grants chat access."""
    if set(params) - {"direction", "page"} or any(len(values) != 1 for values in params.values()):
        return fail("请检查喜欢记录的查询条件", 400, "LIKES_QUERY")
    direction = params.get("direction", [""])[0]
    page = params.get("page", ["0"])[0]
    kinds = {"received": "喜欢我的", "sent": "我喜欢的"}
    if direction not in kinds or not re.fullmatch(r"0|[1-9][0-9]{0,4}", page):
        return fail("请选择喜欢记录的方向和页码", 400, "LIKES_QUERY")
    app = user.app
    owner = str(app.session.uid)
    if not app.session.logged_in or not re.fullmatch("[1-9][0-9]{0,19}", owner):
        return fail("请先登录", 401, "AUTH_REQUIRED")
    unavailable = fail("暂时无法读取喜欢记录，请稍后重试", 503, "LIKES_UNAVAILABLE")
    try:
        result = app.social.album_likes(kinds[direction], page)
    except httpx.HTTPError:
        return unavailable
    if str(app.session.uid) != owner:
        return unavailable
    if result.status == 403 or str(result.code) == "403":
        return fail("当前账号无法查看此列表", 403, "LIKES_DENIED")
    if result.status != 200:
        return unavailable
    if result.data is False and result.raw.strip() == "false":
        rows = []
    elif result.ok and isinstance(result.data, list) and len(result.data) <= 500:
        rows = result.data
    else:
        return unavailable
    seen: set[str] = set()
    items: list[dict] = []
    hidden = False
    for row in rows:
        if not isinstance(row, dict) or provider_declined(row):
            return unavailable
        sender, receiver = str(row.get("uid1") or ""), str(row.get("uid2") or "")
        actor, peer = (receiver, sender) if direction == "received" else (sender, receiver)
        # Never turn a relation ID, a masked user or another account's entry
        # into a clickable identity. Only use the embedded public user card.
        if actor and actor != owner:
            return unavailable
        card = row.get("userInfoList")
        if (
            not actor or not re.fullmatch(r"[1-9][0-9]{0,19}", peer) or owner == peer
            or not isinstance(card, dict) or provider_declined(card) or _record_ids(card) != {peer}
            or any(src.get(flag) not in ("", "0", 0, None) for src in (row, card)
                   for flag in ("hidden", "is_hidden", "masked", "locked", "is_private", "anonymous"))
        ):
            hidden = True
            continue
        if peer in seen:
            continue
        seen.add(peer)
        name = _display(card, "nickname", "userNickName")
        if not name or re.search(r"[\x00-\x1f\ud800-\udfff]", name):
            hidden = True
            continue
        items.append({
            "id": peer, "nickname": name[:60],
            "avatar": portrait_url(card.get("portrait") or card.get("avatar")),
            "kind": "超级喜欢" if row.get("type") == "超级喜欢" else "喜欢",
        })
    index = int(page)
    return {"ok": True, "direction": direction, "page": index, "items": items, "hidden": hidden,
            "next_page": index + 1 if rows and index < 99999 else None}, 200


def _public_showcase(row: dict) -> dict:
    """Only the display fields of the already returned user card, never applications."""
    out = {}
    def allowed(name: str) -> bool:
        flags = ("hidden", "is_private", "is_hidden", "anonymous", "masked",
                 f"hide_{name}", f"{name}_hidden", f"{name}_private", f"{name}_anonymity")
        if any(str(row[k]).strip().lower() not in {"0", "false", "off", "no"} for k in flags if k in row):
            return False
        return all(str(row[k]).strip().lower() in {"已通过", "通过", "approved"}
                   for k in (f"{name}_review_status", f"{name}_status") if k in row)
    mbti = _display(row, "mbti").upper()
    if allowed("mbti") and re.fullmatch(r"[IE][NS][FT][JP](?:-[AT])?", mbti):
        out["public_mbti"] = mbti
    raw = row.get("tag")
    if isinstance(raw, str) and len(raw) <= 512 and allowed("tag"):
        tags = [
            name for name in dict.fromkeys(value.strip() for value in raw.split(","))
            if name.lower() not in {"", "null", "undefined", "0"} and len(name) <= 24
            and not re.search(r'[<>/{}\[\]\x00-\x1f\ud800-\udfff]', name)
        ]
        if tags:
            out["public_tags"] = tags[:12]
    # Some endpoints also include unreviewed audio. A path and duration alone
    # are not a publication decision. Do not contact another person's review API.
    duration = str(row.get("audio_duration") or "")
    if (allowed("audio") and re.fullmatch("[1-9][0-9]?", duration) and 5 <= int(duration) <= 60
            and any(k in row for k in ("audio_status", "audio_review_status"))):
        audio = audio_url(row.get("audio"))
        if audio and re.fullmatch(r"/audio/[\w./-]+\.mp3", urlsplit(audio).path, re.ASCII | re.I):
            out["public_intro"] = {"src": audio, "duration": int(duration)}
    return out


def public_profile(result: Any, target: str) -> Reply:
    """Render only the requested record from the existing public profile read.

    Do not call owner-only review APIs or fetch more people to fill missing fields.
    """
    row = own_record(result, target)
    if row is None:
        return fail("未能核对用户资料，请稍后重试", 503, "PROFILE_UNAVAILABLE")
    card = N.normalize_user(row)
    if not card or str(card.get("id")) != target:
        return fail("返回的用户资料不匹配，请重新加载", 503, "PROFILE_UNAVAILABLE")
    card.pop("friend_remark", None)
    card.pop("friend_tag", None)
    photos = [url for value in N.public_album_photos(row) if (url := portrait_url(value))]
    if photos:
        card["public_photos"] = photos
    card.update(_public_showcase(row))
    return {"ok": True, "items": [card], "list": [card], "count": 1}, 200


def _persist_current(user: Any, version: int, changes: dict[str, str]) -> bool:
    # Never write a stale profile over a later edit, including one from a
    # different worker. Failed snapshot writes must never trigger a new POST.
    with user.lock:
        if user.runtime_retired or version != user.display_revision:
            return False
        if user.save_display is not None and changes:
            try:
                saved = user.save_display(version, changes)
            except Exception:
                return False
            if saved is None:
                return False
            user.apply_display(*saved)
        else:
            user.apply_display(version + int(bool(changes)), changes)
        user.persist()
        return True


def read_me(user: Any) -> Reply:
    app = user.app
    session = app.session
    uid = str(session.uid)
    version = user.display_revision
    try:
        result = app.profile.get_me()
    except httpx.HTTPError:
        return fail("个人资料暂时无法加载，请稍后再试", 503, "PROFILE_UNAVAILABLE")
    row = own_record(result, uid)
    if not row or str(session.uid) != uid:
        return fail("未能核对当前账号资料，请稍后刷新", 503, "PROFILE_UNAVAILABLE")
    # Do not return raw login responses, address history, credentials or other users.
    changes: dict[str, str] = {}
    nickname = _profile_value(row, "nickname")
    if nickname:
        changes["nickname"] = nickname
    image_fields = ("portrait", "avatar", "headimg", "head_img", "userPortrait")
    if any(key in row for key in image_fields):
        value = next(row[key] for key in image_fields if key in row)
        changes["portrait"] = N.resolve_media_url(_display({"portrait": value}, "portrait"))
    for key in ("rp_verify_time", "vip", "svip"):
        value = str(row.get(key, ""))
        if re.fullmatch(r"[0-9]{1,13}", value):
            changes[key] = value
    city = _profile_value(row, "city")
    if any(key in row for key in _FIELD_SOURCES["city"]):
        changes["region"] = city
    if not _persist_current(user, version, changes):
        return fail("资料已变化或暂时无法保存，请重新加载", 503, "PROFILE_UNAVAILABLE")
    who = N.session_user_dto(app.whoami(), row)
    who.update(
        age=_display(row, "age"), gender=_display(row, "gender", "sex"),
        property=_display(row, "property"), signature=_profile_value(row, "signature"),
        city=city,
    )
    return {"ok": True, "user": who, "items": [who], "list": [who]}, 200


def reset_history(user: Any, title: str) -> Reply:
    """v162 ResetList.time is a prior change, not a balance or a quote."""
    if title not in {"昵称", "属性"}:
        return fail("不支持查询这项修改记录")
    uid = str(user.app.session.uid)
    unavailable = fail("暂未读到修改记录", 503, "PROFILE_HISTORY_UNAVAILABLE")
    try:
        result = user.app.profile.reset_num(title)
    except httpx.HTTPError:
        return unavailable
    if result.status != 200 or str(user.app.session.uid) != uid:
        return unavailable
    # In these two views only, literal false represents no prior record.
    if result.data is False and result.raw.strip() == "false":
        return {"ok": True, "type": title, "last_changed": None}, 200
    if not result.ok:
        return unavailable
    for row in _records(result.data):
        if any(str(row[k]) != uid for k in ("uid", "userId", "userID", "userid", "user_id")
               if row.get(k) not in ("", None)):
            return unavailable
        if row.get("type") not in (None, "", title):
            return unavailable
        raw = str(row.get("time") or "")
        if re.fullmatch(r"[0-9]{10}|[0-9]{13}", raw):
            seconds = int(raw[:10])
            if 1_200_000_000 <= seconds <= time.time() + 300:
                return {"ok": True, "type": title, "last_changed": seconds}, 200
    return unavailable


def mutation_status(result: Any, *, extra_success: tuple[str, ...] = ()) -> tuple[str, str]:
    """Allow explicit success, not arbitrary text that happened to arrive over HTTP 200."""
    obj = result.data if isinstance(result.data, Mapping) else {}
    text = str(result.message or obj.get("msg") or (
        result.data if isinstance(result.data, str) else ""
    ) or "").strip().rstrip("。！!")
    code = str(result.code or "")
    if result.status == 429 or code == "429":
        return "error", "修改过于频繁，请稍后再试"
    # Gateway errors may arrive either as HTTP errors or inside HTTP 200.
    # In both cases we must not delete an object already under review.
    if (result.status <= 0 or result.status == 408 or result.status >= 500
            or code == "408" or re.fullmatch(r"5[0-9]{2}", code)):
        return "unknown", ""
    issue = write_issue(result)
    if any(t in text for t in PENDING) and (issue == "conflict" or provider_declined(result.data)):
        return "unknown", ""
    for marker, message in FAILURES.items():
        if marker in text:
            return "error", message
    if (result.status in (400, 401, 403, 422) or code in {"400", "401", "403", "700"}
            or provider_declined(result.data)):
        return "error", "账号服务未允许此项修改，请检查实名状态或修改次数"
    if result.status != 200 or not result.ok:
        return "unknown", ""
    if issue == "conflict":
        return "unknown", ""
    if issue == "review" or any(t in text for t in PENDING):
        return "review", ""
    if text.lower() in SUCCESS or text in extra_success or result.data is True or (code == "200" and not text):
        return "ok", ""
    return "unknown", ""


def _portrait_result(result: Any, uid: str) -> str:
    if result.status != 200 or not result.ok:
        return ""
    if isinstance(result.data, str):
        return portrait_url(result.data)
    if write_issue(result):
        return ""
    for obj in _records(result.data, expected_uid=uid):
        for key in ("portrait", "userPortrait", "avatar"):
            url = portrait_url(obj.get(key))
            if url:
                return url
    return ""


def _read_back(user: Any, field: str, value: str) -> Reply:
    # A read can establish the current value, never trigger a second write.
    data, _ = read_me(user)
    observed = data.get("user", {})
    actual = observed.get(field)
    if field == "city" and actual:
        try:
            actual = region_name(actual)
        except ValueError:
            pass
    if field == "gender":
        actual = GENDER.get(actual)
    if actual == value:
        observed[field] = actual
        return {"ok": True, "user": observed, "confirmed_by": "profile"}, 200
    return uncertain()


# The caller saw one field at a time; changes on another device to unrelated
# fields should not invalidate this edit. The provider remains the authority.
_FIELD_SOURCES = {
    "nickname": ("nickname", "userNickName", "nick", "name"),
    "signature": ("signature", "description"), "city": ("region", "city", "area"),
    "gender": ("gender", "sex"), "property": ("property",), "age": ("age",),
}


def _form_value(field: str, text: str) -> str:
    if field == "gender":
        return GENDER.get(text.lower(), "")
    if field == "property" and text not in {"Z", "B", "双"}:
        return ""
    if field == "age" and not (re.fullmatch(r"[0-9]{2}", text) and 18 <= int(text) <= 50):
        return ""
    if field == "city" and text:
        try:
            return region_name(text)
        except ValueError:
            pass  # historical free-text region
    return text


def _remember_value(user: Any, field: str, value: str, version: int) -> bool:
    changes = {}
    if field == "nickname" and value:
        changes["nickname"] = value
    if field == "city":
        changes["region"] = value
    return _persist_current(user, version, changes)


def verify_nickname(user: Any, *, expected: str = "", account: dict | None = None,
                    owner: str = "", version: int | None = None, inspect_only: bool = False) -> Reply:
    """A resetNew acknowledgement is not a published nickname.

    Read the two owner-scoped views, never the visitor endpoint. Don't use
    read_me's display DTO: its session fallback can echo an unconfirmed edit.
    """
    app = user.app
    uid = owner or str(app.session.uid)
    revision = user.display_revision if version is None else version
    if not app.session.logged_in or not uid or str(app.session.uid) != uid:
        return uncertain("登录状态已变化，请刷新后核对昵称")
    current = _profile_value(account if account is not None else account_row(app), "nickname")
    if not current or (expected and current != expected) or str(app.session.uid) != uid:
        return uncertain("还未从账号资料核对到新昵称，请稍后核对，不要重复提交")
    try:
        # With no target the adapter uses getUserAttributes for the current
        # account. A failed read must never spend a second rename card.
        public = own_record(app.profile.get_user(timeout=6), uid) or {}
    except httpx.HTTPError:
        public = {}
    if str(app.session.uid) != uid or not app.session.logged_in or user.display_revision != revision:
        return uncertain("资料已变化，请刷新核对昵称")
    published = _profile_value(public, "nickname")
    if published != current:
        reply, status = uncertain("账号资料和公开资料的昵称尚未核对一致，请稍后核对，不要重复提交")
        if inspect_only and published:
            reply["public_nickname"] = published
        return reply, status
    if not inspect_only and not _remember_value(user, "nickname", current, revision):
        return uncertain("资料已变化，请刷新核对昵称")
    return {"ok": True, "user": {"nickname": current}, "confirmed_by": "profile"}, 200


def _check_edit(user: Any, data: Mapping[str, Any], field: str, value: str) -> Reply | None:
    previous = data.get("previous")
    if not isinstance(previous, str) or len(previous) > 500:
        return fail("请重新打开资料后再试")
    if field in {"nickname", "property"} and data.get("card_confirmed") is not True:
        return fail("请先确认可能消耗的卡片")
    version = user.display_revision
    live = account_row(user.app)
    names = _FIELD_SOURCES[field]
    if not live or (previous and not any(key in live for key in names)):
        return {
            "ok": False, "code": "PROFILE_CHECK_FAILED", "outcome": "not_submitted",
            "error": "暂时无法核对原资料，本项没有提交",
        }, 503
    current = _form_value(field, _profile_value(live, field))
    if current == value:
        if field == "nickname":
            reply, status = verify_nickname(user, expected=value, account=live, version=version)
            return {**reply, "changed": False}, status
        if not _remember_value(user, field, current, version):
            return uncertain("资料已变化，请刷新核对")
        return {"ok": True, "user": {field: value}, "confirmed_by": "profile", "changed": False}, 200
    if field == "gender" and str(live.get("rp_verify_time") or "0") != "0":
        return fail("已实名账号不能修改性别，请刷新资料", 409, "PROFILE_REJECTED")
    if current != _form_value(field, previous.strip()):
        if not _remember_value(user, field, current, version):
            return uncertain("资料已变化，请刷新核对")
        return {
            "ok": False, "code": "PROFILE_EDIT_CONFLICT", "outcome": "not_submitted",
            "error": "资料已有更新，请核对后再保存", "user": {field: current},
        }, 409
    return None


def edit(user: Any, data: Mapping[str, Any]) -> Reply:
    title = str(data.get("type") or data.get("type_") or "")
    title = ALIASES.get(title, title)
    try:
        value = clean_value(title, data.get("value"), verified=user.app.session.is_realname)
    except ValueError as exc:
        return fail(str(exc))
    field = FIELDS[title]
    owner = str(user.app.session.uid)
    # Existing open Web tabs did not send a baseline.
    if "previous" in data:
        checked = _check_edit(user, data, field, value)
        if checked is not None:
            return checked
    version = user.display_revision
    try:
        result = user.app.profile.reset_personal(value, type_=title)
    except httpx.HTTPError:
        return uncertain()
    state, message = mutation_status(result)
    if state == "error":
        return fail(message, 409, "PROFILE_REJECTED")
    if state == "review":
        return uncertain("资料已提交审核，通过后会更新")
    if field == "nickname":
        return verify_nickname(user, expected=value, owner=owner, version=version)
    if state != "ok":
        return _read_back(user, field, value)
    if not _remember_value(user, field, value, version):
        return uncertain("修改已提交，请刷新核对最新资料")
    return {"ok": True, "user": {field: value}}, 200


def change_portrait(user: Any, part: UploadPart) -> Reply:
    try:
        jpeg = prepare_jpeg(part, portrait=True)
    except ImageInputError as exc:
        return fail(str(exc), exc.status, "PORTRAIT_INVALID")
    version = user.display_revision
    try:
        result = user.app.profile.reset_portrait(jpeg)
    except httpx.HTTPError:
        return uncertain()
    state, message = mutation_status(result)
    if state == "error":
        return fail(message, 409, "PROFILE_REJECTED")
    if state == "review":
        return uncertain("头像已提交审核，通过后会更新")
    url = _portrait_result(result, str(user.app.session.uid))
    if not url:
        if state == "ok":
            previous = N.resolve_media_url(user.app.session.portrait)
            data, _ = read_me(user)
            current = portrait_url(data.get("user", {}).get("avatar"))
            if current and current != previous:
                return {"ok": True, "confirmed_by": "profile", "user": data["user"]}, 200
            return uncertain("头像已提交，请稍后刷新查看新头像")
        return uncertain()
    if not _persist_current(user, version, {"portrait": url}):
        return uncertain("头像已提交，请刷新核对最新资料")
    return {"ok": True, "user": {"avatar": url, "portrait": url, "avatar_fallback": ""}}, 200
