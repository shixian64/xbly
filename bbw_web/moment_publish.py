"""Publish new, explicitly public media to the current APK account only."""
from __future__ import annotations

import json
import re
import time
from typing import Any, Mapping

import httpx

from . import flash_photo as media
from . import moment_clip, profile_images
from .write_journal import UploadedObjects
from .account_response import confirmed_unreferenced, gateway_unknown, provider_declined, write_issue

PATH = "/api/moments/publish-media"
UPLOAD = ("动态附件", moment_clip.MAX_BYTES + 64 * 1024, 9)
FIELDS = frozenset({"text", "topic", "kind", "visibility_scope", "comment_mode", "confirm_public"})
Reply = tuple[dict[str, Any], int]


def _refusal(message: str, status: int = 400) -> Reply:
    return {"ok": False, "outcome": "not_submitted", "error": message, "retryable": False}, status


def _uncertain() -> Reply:
    return {"ok": False, "outcome": "unknown", "retryable": False,
            "error": "暂未确认发布结果，请先查看我的动态，避免重复发布"}, 202


def _verdict(result: Any) -> str:
    # Publishing is moderated. Acceptance never proves that a post is live.
    status, code = result.status, str(result.code or "")
    if gateway_unknown(result):
        return "unknown"
    if status in {400, 401, 403, 413, 422, 429} or code in {"400", "401", "403", "429", "700"}:
        return "declined"
    if status != 200:
        return "unknown"
    obj = result.data if isinstance(result.data, dict) else {}
    message = str(result.message or obj.get("msg") or (
        result.data if isinstance(result.data, str) else ""
    ) or "").strip().rstrip("!！。")
    if (any(t in message for t in ("审核中", "待审核", "提交审核", "等待审核"))
            and write_issue(result) == "conflict"):
        return "unknown"
    if (result.data is False or any(t in message for t in (
            "失败", "不成功", "不允许", "未实名", "违规", "敏感", "禁止发布", "过于频繁",
    )) or (provider_declined(obj) and code in {"", "0", "200"})):
        return "declined"
    if write_issue(result) == "conflict":
        return "unknown"
    if result.ok and not provider_declined(obj) and (
        result.data is True or (code == "200" and not message)
        or message in {"成功", "发布成功", "发表成功", "提交成功", "已提交审核", "审核中",
                       "发布成功，等待审核", "已提交审核，请稍等", "等待审核", "待审核"}
    ):
        return "review"
    return "unknown"


def _reply(result: Any, *, discard=None) -> Reply:
    state = _verdict(result)
    if state == "declined":
        if discard is not None:
            if not confirmed_unreferenced(result):
                return _uncertain()
            discard()
        return _refusal("动态未被接受，请检查内容或账号发布权限", 409)
    if state == "review":
        return {"ok": True, "outcome": "review", "submitted": True}, 200
    return _uncertain()


def publish_text(user: Any, text: str, **fields: str) -> Reply:
    try:
        result = user.app.social.publish_post(text, **fields)
    except httpx.HTTPError:
        return _uncertain()
    return _reply(result)


def publish(user: Any, data: Mapping[str, str], files: list[media.UploadPart], *, journal=None) -> Reply:
    app = user.app
    session = app.session
    uid = str(session.uid)
    if not session.logged_in:
        return _refusal("请先登录", 401)
    if not session.is_realname or not re.fullmatch(r"[1-9][0-9]{0,12}", str(session.rp_verify_time)):
        return _refusal("发布照片或视频前，请先在 App 完成实名认证", 403)
    if not re.fullmatch(r"[0-9]{6,18}", str(session.phone or "")):
        return _refusal("请先在 App 绑定手机号", 403)
    # Do not translate private Web asset IDs, caller-supplied URLs, raw
    # filenames, identities or paid backgrounds into provider parameters.
    if set(data) - FIELDS or not all(isinstance(value, str) for value in data.values()):
        return _refusal("请检查动态内容和附件")
    if data.get("visibility_scope") != "公开" or data.get("confirm_public") != "yes":
        return _refusal("照片和视频仅支持明确选择公开发布")
    kind, comments = data.get("kind"), data.get("comment_mode")
    if kind not in {"image", "video"} or comments not in {"open", "private", "closed"}:
        return _refusal("请选择附件类型和评论设置")
    text = data.get("text", "").strip().replace("\r\n", "\n")
    topic = data.get("topic", "").strip()
    if not text or re.search(r"[\x00-\x09\x0b-\x1f\x7f\ud800-\udfff]", text + topic) or "\n" in topic:
        return _refusal("请填写动态内容并检查话题格式")
    if len(text.encode("utf-16-le")) > 4000 or len(topic.encode("utf-16-le")) > 80:
        return _refusal("动态正文最多 2000 字，话题最多 40 字")
    if not 1 <= len(files) <= (1 if kind == "video" else UPLOAD[2]):
        return _refusal("请选择 1 至 9 张照片或 1 个视频")
    if sum(len(f.data) for f in files) > moment_clip.MAX_BYTES:
        return _refusal("附件合计不能超过 20 MB", 413)

    try:
        clip = moment_clip.prepare_clip(files[0]) if kind == "video" else None
        photos = [clip.cover] if clip else [profile_images.prepare_jpeg(f, portrait=False) for f in files]
        if len(set(photos)) != len(photos):
            return _refusal("请移除重复的照片")
        if sum(map(len, photos)) > moment_clip.MAX_BYTES:
            return _refusal("图片过大，请减少照片数量", 413)
    except (profile_images.ImageInputError, moment_clip.ClipError) as exc:
        return _refusal(str(exc), exc.status)

    uploaded = UploadedObjects(journal, "moment", app.im)
    keys, discard = uploaded.keys, uploaded.discard

    def valid_owner() -> bool:
        return session is app.session and str(session.uid) == uid and session.logged_in

    started = time.monotonic()
    try:
        for photo in photos:
            if time.monotonic() - started > 35 or not valid_owner():
                discard()
                return _refusal("上传中断，未发布动态，请稍后再试", 503)
            keys.append(media.upload_image(app.im, photo)["path"])
        if clip and valid_owner():
            keys.append(media.upload_moment_video(app.im, clip.mp4))
    except (httpx.HTTPError, media.FlashPhotoError, OSError):
        discard()
        return _refusal("上传未完成，没有发布动态，请稍后再试", 503)
    if not valid_owner():
        discard()
        return _refusal("登录状态已变化，没有发布动态", 401)

    if not uploaded.reserve():
        discard()
        return _refusal("未能记录附件状态，未发布动态，请稍后再试", 503)
    topics = json.dumps([{"topic": topic}], ensure_ascii=False) if topic else ""
    try:
        result = app.social.publish_post(
            text, visibility_scope="公开", comment_forbid="1" if comments == "closed" else "0",
            hide_comment="1" if comments == "private" else "0", topics=topics,
            pictures=tuple(keys) if not clip else (),
            video=(keys[1], keys[0], clip.width, clip.height, clip.seconds) if clip else None,
        )
    except httpx.HTTPError:
        return _uncertain()
    reply = _reply(result, discard=discard)
    if reply[0].get("submitted"):
        uploaded.accepted()
    return reply
