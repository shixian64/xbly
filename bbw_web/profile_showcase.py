"""Owner-only public profile content. No URL, UID or file path is accepted from the browser."""
from __future__ import annotations

import hashlib
import re
import time
from typing import Any, Mapping

import httpx

from . import flash_photo as media
from . import profile_audio, profile_images
from .account_response import confirmed_unreferenced, provider_declined
from .write_journal import UploadedObjects
from .profile_service import Reply, account_row, audio_url, fail, mutation_status, portrait_url, uncertain

MAX_PHOTOS = 9
MAX_PHOTO_BODY = 18 * 1024 * 1024 + 64 * 1024
UPLOADS = {
    "/api/profile/avatar": ("头像", profile_images.MAX_BODY_BYTES, 1),
    "/api/profile/album": ("相册照片", MAX_PHOTO_BODY, MAX_PHOTOS),
    "/api/profile/tags": ("申请材料", MAX_PHOTO_BODY, MAX_PHOTOS),
    "/api/profile/intro": ("语音介绍", profile_audio.MAX_BODY_BYTES, 1),
}
WRITES = frozenset(UPLOADS) | {
    "/api/profile/reset", "/api/profile/nick", "/api/profile/privacy", "/api/profile/remarks",
    "/api/profile/album/remove", "/api/profile/intro/remove", "/api/profile/feedback",
}
_UNAVAILABLE = object()


def _payload(user: Any, call, *, allow_empty=False):
    uid = str(user.app.session.uid)
    try:
        result = call()
    except httpx.HTTPError:
        return _UNAVAILABLE
    if result.status != 200 or str(user.app.session.uid) != uid:
        return _UNAVAILABLE
    # Only these APK reads use the literal response false to mean "no row".
    if allow_empty and result.data is False and result.raw.strip() == "false":
        return None
    data = result.data
    if not result.ok or provider_declined(data):
        return _UNAVAILABLE
    if isinstance(data, dict):
        if not _belongs(data, user):
            return _UNAVAILABLE
        data = data.get("json_obj", data.get("data", data))
    return data if not provider_declined(data) else _UNAVAILABLE


def _belongs(row: Any, user: Any) -> bool:
    return isinstance(row, dict) and not provider_declined(row) and all(
        str(row[key]) == str(user.app.session.uid) for key in ("uid", "userID", "userId", "userid", "user_id")
        if row.get(key) not in (None, "")
    )


def _text(value: Any, limit: int = 120) -> str:
    if type(value) not in (str, int):
        return ""
    text = str(value).strip()
    if len(text) > limit or re.search(r"[\0-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", text):
        return ""
    return text


def _revision(*values: str) -> str:
    """Stale edit check, not a user ID, upload path, or authorization token."""
    return hashlib.sha256("\n".join(values).encode("utf-8")).hexdigest()[:24]


def album(user: Any) -> Reply:
    data = _payload(user, user.app.profile.get_album, allow_empty=True)
    if data is None:
        return {"ok": True, "photos": [], "status": "", "revision": "", "can_apply": True}, 200
    if not _belongs(data, user):
        return fail("相册暂时无法加载，请稍后再试", 503, "ALBUM_UNAVAILABLE")
    raw = data.get("album")
    urls = raw.split(",") if isinstance(raw, str) else raw if isinstance(raw, list) else []
    if len(urls) > MAX_PHOTOS:
        return fail("相册超过 9 张，无法在网页完整核对，请在 App 管理", 409, "ALBUM_TOO_LARGE")
    photos = [portrait_url(path) for path in urls]
    number = _text(data.get("id"), 24)
    status = _text(data.get("status"), 30)
    if not status or not photos or not all(photos) or not re.fullmatch(r"[1-9][0-9]*", number):
        return fail("相册信息不完整，请稍后刷新", 503, "ALBUM_UNAVAILABLE")
    return {
        "ok": True, "photos": photos, "status": status, "album_id": number,
        "revision": _revision(number, status, *photos), "can_apply": status in {"已拒绝", "已驳回", "未通过"},
        "can_remove": status in {"已通过", "待审核", "审核中", "已拒绝", "已驳回", "未通过"},
    }, 200


def intro(user: Any) -> Reply:
    data = _payload(user, user.app.profile.get_audio_review, allow_empty=True)
    pending = data is not None
    if not pending:
        data = account_row(user.app)
    if not _belongs(data, user) or not data or (not pending and "audio" not in data):
        return fail("语音介绍暂时无法读取，请稍后再试", 503, "INTRO_UNAVAILABLE")
    path = _text(data.get("audio"), 2048)
    if not pending and data.get("audio") in ("", "0", None, 0):
        return {"ok": True, "audio": "", "status": "", "revision": "", "can_apply": True}, 200
    audio = audio_url(path)
    duration = _text(data.get("audio_duration"), 4)
    if not audio or not re.fullmatch(r"[0-9]{1,3}", duration):
        return fail("未能读取完整的语音信息，请稍后刷新", 503, "INTRO_UNAVAILABLE")
    return {
        "ok": True, "audio": audio, "duration": int(duration),
        "status": "审核中" if pending else "已通过", "can_remove": True, "can_apply": False,
        "revision": _revision(path, duration, str(pending)),
    }, 200


def _tag_list(value: Any) -> list | None:
    if isinstance(value, dict):
        value = value.get("list", value.get("items"))
    if isinstance(value, list) and len(value) <= 500 and all(isinstance(t, dict) for t in value):
        return value
    return None


def tags(user: Any) -> Reply:
    provider = user.app.profile
    catalog = _payload(user, provider.available_tags, allow_empty=True)
    all_tags = [] if catalog is None else _tag_list(catalog)
    mine = _payload(user, provider.personal_tags, allow_empty=True)
    applications = [] if mine is None else _tag_list(mine)
    if all_tags is None or applications is None or any(not _belongs(row, user) for row in applications):
        return fail("标签与申请记录暂时无法加载，请稍后再试", 503, "TAGS_UNAVAILABLE")
    state = {}
    for row in applications:
        tag = _text(row.get("tag"), 40)
        status = _text(row.get("status"), 24)
        if not tag or not status:
            return fail("申请记录不完整，请稍后刷新", 503, "TAGS_UNAVAILABLE")
        if tag not in state or state[tag] == "已拒绝":
            state[tag] = status
    items = {}
    for row in all_tags:
        tag = _text(row.get("tag"), 40)
        if tag and not provider_declined(row) and tag not in items:
            status = state.get(tag, "")
            items[tag] = {
                "tag": tag, "status": status, "can_apply": status in {"", "已拒绝"},
                "description": _text(row.get("description"), 500), "award": _text(row.get("award")),
            }
    for tag, status in state.items():
        items.setdefault(tag, {"tag": tag, "status": status, "can_apply": False})
    return {"ok": True, "items": list(items.values())}, 200


def personality(user: Any) -> Reply:
    try:
        result = user.app.profile.personality()
    except httpx.HTTPError:
        result = None
    if result is not None and result.status == 200:
        if result.data is False and result.raw.strip() == "false":
            return {"ok": True, "type": "", "description": ""}, 200
        if result.ok and _belongs(result.data, user):
            name = _text(result.message, 8).upper()
            if re.fullmatch(r"[IE][NS][FT][JP](?:-[AT])?", name):
                return {"ok": True, "type": name, "description": _text(result.extra, 1200)}, 200
            if not name:
                return {"ok": True, "type": "", "description": ""}, 200
    return fail("性格测试结果暂时无法读取", 503, "PERSONALITY_UNAVAILABLE")


def feedback(user: Any, data: Mapping[str, Any]) -> Reply:
    content = _text(data.get("content"), 500)
    if not content or not isinstance(data.get("content"), str):
        return fail("请填写 1 至 500 字的反馈")
    try:
        result = user.app.profile.feedback(content)
    except httpx.HTTPError:
        return uncertain("暂时无法确认反馈是否送达，请不要重复提交")
    state, message = mutation_status(result, extra_success=("反馈成功", "提交成功"))
    if state == "error":
        return fail(message, 409, "FEEDBACK_REJECTED")
    if state == "ok":
        return {"ok": True}, 200
    return uncertain("暂时无法确认反馈是否送达，请不要重复提交")


def remove(user: Any, data: Mapping[str, Any], *, audio: bool) -> Reply:
    if data.get("confirm") is not True:
        return fail("请确认要移除这项展示")
    load = intro if audio else album
    current, status = load(user)
    if status != 200:
        return current, status
    if not current.get("can_remove") or data.get("revision") != current["revision"]:
        return fail("资料已变化，请刷新后再确认", 409, "PROFILE_CHANGED")
    try:
        if audio:
            result = user.app.profile.set_audio("", "")
        else:
            result = user.app.profile.remove_album(current["album_id"])
    except httpx.HTTPError:
        result = None
    after, check_status = load(user)
    if check_status == 200 and after.get("revision") == "":
        return after, 200
    if result is not None:
        state, message = mutation_status(result)
        if state == "error":
            return fail(message, 409, "PROFILE_REJECTED")
    return uncertain("暂未确认移除结果，请刷新核对")


def _can_apply(user: Any, path: str, data: Mapping[str, Any]) -> Reply:
    if path == "/api/profile/tags":
        current, status = tags(user)
        if status != 200:
            return current, status
        if not any(t["tag"] == data.get("tag") and t["can_apply"] for t in current["items"]):
            return fail("这个标签不能再次申请，请刷新核对", 409, "TAG_UNAVAILABLE")
    else:
        current, status = intro(user) if path == "/api/profile/intro" else album(user)
        if status != 200:
            return current, status
        if not current.get("can_apply") or current["revision"] != data.get("revision", ""):
            return fail("已有内容或审核状态已变化，请先刷新核对", 409, "PROFILE_CHANGED")
    return {"ok": True}, 200


def submit(user: Any, path: str, data: Mapping[str, Any], files: list[media.UploadPart], *, journal=None) -> Reply:
    if path not in {"/api/profile/intro", "/api/profile/album", "/api/profile/tags"}:
        return fail("不支持这项操作")
    allowed = {"tag"} if path == "/api/profile/tags" else {"revision"}
    if set(data) - allowed or not 1 <= len(files) <= UPLOADS[path][2]:
        return fail("请检查上传的文件和资料")
    audio = path == "/api/profile/intro"
    current, status = _can_apply(user, path, data)
    if status != 200:
        return current, status
    try:
        if audio:
            mp3, duration = profile_audio.prepare_voice(files[0])
        else:
            # Validate all images before uploading even the first one.
            photos = [profile_images.prepare_jpeg(f, portrait=path == "/api/profile/album") for f in files]
            if len(set(photos)) != len(photos):
                return fail("请移除重复的照片")
    except (profile_images.ImageInputError, profile_audio.AudioInputError) as exc:
        return fail(str(exc), exc.status, "PROFILE_MEDIA_INVALID")

    uploaded = UploadedObjects(journal, path, user.app.im)
    keys, discard = uploaded.keys, uploaded.discard

    try:
        if audio:
            keys.append(media.upload_voice_intro(user.app.im, mp3))
        else:
            started = time.monotonic()
            for photo in photos:
                if time.monotonic() - started > 35:
                    discard()
                    return fail("上传时间过长，请减少照片数量后再试", 503, "PROFILE_UPLOAD_FAILED")
                keys.append(media.upload_image(user.app.im, photo)["path"])
    except (httpx.HTTPError, media.FlashPhotoError, OSError):
        discard()
        return fail("上传未完成，未提交审核，请稍后重试", 503, "PROFILE_UPLOAD_FAILED")

    if not uploaded.reserve():
        discard()
        return fail("未能记录附件状态，未提交审核，请稍后再试", 503, "PROFILE_UPLOAD_FAILED")
    try:
        provider = user.app.profile
        if audio:
            result = provider.set_audio(keys[0], str(duration))
        elif path == "/api/profile/album":
            result = provider.submit_album(keys)
        else:
            result = provider.apply_tag(str(data["tag"]), keys)
    except httpx.HTTPError:
        return uncertain("提交结果待确认，请刷新查看审核进度")
    state, message = mutation_status(result, extra_success=("提交成功", "申请成功"))
    if state == "error" and confirmed_unreferenced(result):
        discard()
        return fail(message, 409, "PROFILE_REJECTED")
    if state in {"ok", "review"}:
        uploaded.accepted()
        return {"ok": True, "submitted": True}, 200
    # No implicit re-post or deletion after an ambiguous acknowledgement:
    # the provider may already be reviewing these exact objects.
    return uncertain("提交结果待确认，请刷新查看审核进度")
