"""Read-only compatibility playback for a private JD voice already archived here."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import shutil
import subprocess
from threading import BoundedSemaphore
from typing import Any
import uuid

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from bbw_prod.db import session_scope
from bbw_prod.models import Conversation, MediaObject, Message, utcnow
from bbw_web.media_archive import is_adts_audio


MAX_INPUT = 4 * 1024 * 1024
MAX_SECONDS = 180
# CBR 64 kbit/s, with a little room for encoder padding.
MAX_OUTPUT = MAX_SECONDS * 8000 + 4096
_SLOTS = BoundedSemaphore(2)


class VoiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    # These are selectors, never authority. Neither URLs nor storage keys are accepted.
    account: str = Field(pattern=r"^[1-9][0-9]{0,19}$")
    peer: str = Field(pattern=r"^[1-9][0-9]{0,19}$")
    message_id: str = Field(pattern=r"^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")


@dataclass(frozen=True)
class _Clip:
    media_id: uuid.UUID
    bucket: str
    key: str
    size: int
    digest: str


def _missing() -> HTTPException:
    return HTTPException(status_code=404, detail="语音不存在或已过期")


def _current_clip(identity: Any, selector: VoiceRequest) -> _Clip:
    """Only the requesting participant's current, unrevoked archive copy."""
    if str(identity.upstream_uid) != selector.account:
        raise _missing()
    owner = identity.user_id
    now = utcnow()
    query = (
        select(MediaObject.id, MediaObject.r2_bucket, MediaObject.r2_object_key,
               MediaObject.size_bytes, MediaObject.sha256)
        .select_from(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .join(MediaObject, MediaObject.message_id == Message.id)
        .where(
            Message.owner_user_id == owner, Conversation.owner_user_id == owner,
            MediaObject.owner_user_id == owner,
            Conversation.kind == "direct", Conversation.peer_upstream_uid == selector.peer,
            Message.provider == "tim", Message.upstream_message_id == selector.message_id,
            Message.extra_data["message_provider"].astext == "jd-chat",
            Message.message_type == "audio", Message.status != "revoked",
            Message.retention_expires_at > now,
            (Message.extra_data["revoked"].astext.is_(None)
             | Message.extra_data["revoked"].astext.in_(("false", "0"))),
            MediaObject.kind == "audio", MediaObject.status == "available",
            MediaObject.retention_expires_at > now, MediaObject.deleted_at.is_(None),
            MediaObject.size_bytes.between(1, MAX_INPUT),
            MediaObject.source_url == Message.extra_data["media_report"]["url"].astext,
            MediaObject.source_url != "",
        )
        .order_by(MediaObject.created_at.desc(), MediaObject.id.desc())
        .limit(1)
    )
    with session_scope() as db:
        row = db.execute(query).first()
        if not row:
            raise _missing()
        return _Clip(*row)


def _compatible_mp3(data: bytes) -> bytes:
    # Historical ADTS was tagged audio/mpeg. Never pass a URL, user-supplied
    # format or a playlist to the decoder; only a bounded, verified object.
    if is_adts_audio(data):
        fmt = "aac"
    elif data.startswith((b"#!AMR\n", b"#!AMR-WB\n")):
        fmt = "amr"
    elif data.startswith(b"ID3") or (
        len(data) >= 4 and data[0] == 0xFF and data[1] & 0xE6 == 0xE2
    ):
        fmt = "mp3"
    else:
        raise HTTPException(status_code=415, detail="暂不支持此语音格式")
    executable = shutil.which("ffmpeg")
    if not executable:
        raise HTTPException(status_code=503, detail="语音兼容播放暂不可用")
    try:
        output = subprocess.run(
            [
                executable, "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror",
                "-max_alloc", "16777216", "-protocol_whitelist", "pipe",
                "-threads", "1", "-f", fmt, "-i", "pipe:0",
                "-map", "0:a:0", "-map_metadata", "-1", "-vn", "-sn", "-dn",
                "-t", str(MAX_SECONDS + 1), "-threads", "1", "-ac", "1", "-ar", "24000",
                "-codec:a", "libmp3lame", "-b:a", "64k", "-write_xing", "0",
                "-id3v2_version", "0", "-f", "mp3", "pipe:1",
            ],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=6, check=True,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        raise HTTPException(status_code=422, detail="无法解码这条语音") from None
    if not output or len(output) > MAX_OUTPUT:
        raise HTTPException(status_code=422, detail="语音为空或时长超限")
    return output


def play_archived_voice(persistence: Any, identity: Any, selector: VoiceRequest) -> bytes:
    if not persistence.rate_limit(f"voice-playback:{identity.user_id}", limit=30, window_seconds=60):
        raise HTTPException(status_code=429, detail="请稍后再试")
    if not _SLOTS.acquire(blocking=False):
        raise HTTPException(status_code=503, detail="兼容播放繁忙，请稍后再试")
    try:
        clip = _current_clip(identity, selector)
        # Do not keep a DB transaction open over storage or decoding.
        try:
            storage = persistence.get_r2_storage()
            if storage.bucket != clip.bucket:
                raise ValueError("bucket mismatch")
            data = storage.get_bytes(clip.key, max_bytes=clip.size)
        except Exception:
            raise HTTPException(status_code=503, detail="语音暂不可用") from None
        if not data or len(data) != clip.size or hashlib.sha256(data).hexdigest() != clip.digest:
            raise _missing()
        output = _compatible_mp3(data)
        if _current_clip(identity, selector) != clip:
            raise _missing()
        return output
    finally:
        _SLOTS.release()
