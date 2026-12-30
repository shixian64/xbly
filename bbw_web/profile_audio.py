"""Bounded local conversion of a microphone take for the profile, not IM."""
from __future__ import annotations

import shutil
import subprocess

from .flash_photo import UploadPart

MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_BODY_BYTES = MAX_FILE_BYTES + 32 * 1024
SAMPLE_RATE = 24000
MIN_SECONDS = 5
MAX_SECONDS = 60


class AudioInputError(ValueError):
    def __init__(self, message: str, status: int = 400):
        self.status = status
        super().__init__(message)


def _recording_format(data: bytes) -> str:
    if data.startswith(b"\x1aE\xdf\xa3"):
        return "webm"
    if data[4:8] == b"ftyp":
        return "mp4"
    if data.startswith(b"OggS"):
        return "ogg"
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
    raise AudioInputError("无法读取这段录音，请重新录制", 415)


def _convert(payload: bytes, options: list[str]) -> bytes:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AudioInputError("当前服务暂时无法处理语音", 503)
    # No uploaded file name/URL, remote references, playlists or local paths.
    # -t bounds even a highly compressed input. Do not leak ffmpeg diagnostics.
    try:
        result = subprocess.run(
            [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-max_alloc", "33554432",
             "-protocol_whitelist", "pipe", "-threads", "1", *options, "pipe:1"],
            input=payload, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioInputError("语音处理超时，请稍后再试", 503) from exc
    if result.returncode or not result.stdout:
        raise AudioInputError("录音格式未受支持，请换用其他浏览器重试", 415)
    return result.stdout


def prepare_voice(part: UploadPart) -> tuple[bytes, int]:
    data = part.data
    if not data or len(data) > MAX_FILE_BYTES:
        raise AudioInputError("录音过大或没有声音，请重新录制", 413)
    pcm = _convert(data, [
        "-probesize", str(MAX_FILE_BYTES), "-analyzeduration", "3000000",
        "-f", _recording_format(data), "-i", "pipe:0", "-map", "0:a:0",
        "-vn", "-dn", "-sn", "-t", str(MAX_SECONDS + 1),
        "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le",
    ])
    seconds = len(pcm) / (2 * SAMPLE_RATE)
    # MediaRecorder can add a fraction of an audio packet at automatic stop.
    if not MIN_SECONDS <= seconds <= MAX_SECONDS + 0.25:
        raise AudioInputError("语音介绍需为 5 至 60 秒")
    audio = _convert(pcm[:2 * SAMPLE_RATE * MAX_SECONDS], [
        "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "pipe:0",
        "-map_metadata", "-1", "-codec:a", "libmp3lame", "-b:a", "64k", "-f", "mp3",
    ])
    return audio, min(MAX_SECONDS, round(seconds))
