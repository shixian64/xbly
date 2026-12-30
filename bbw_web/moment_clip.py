"""Bounded, local-only preparation of a short video for an original-service post."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

from .flash_photo import UploadPart
from .profile_images import prepare_jpeg

MAX_BYTES = 20 * 1024 * 1024
MAX_SECONDS = 60
_SLOTS = threading.BoundedSemaphore(2)
_READ = (
    "-v", "error", "-max_alloc", "67108864", "-protocol_whitelist", "file",
    "-f", "mov", "-enable_drefs", "0", "-use_absolute_path", "0", "-max_streams", "5",
    "-probesize", "2097152", "-analyzeduration", "3000000", "-threads", "2", "-max_pixels", "8847360",
)


class ClipError(ValueError):
    def __init__(self, message: str, status: int = 400):
        self.status = status
        super().__init__(message)


@dataclass(frozen=True)
class Clip:
    mp4: bytes
    cover: bytes
    width: int
    height: int
    seconds: int


def _run(args: list[str], timeout: int, *, probe: bool = False) -> bytes:
    # Only literal arguments and private server-assigned filenames. Never
    # leak the diagnostic stream, embedded names, paths or tags in errors.
    try:
        result = subprocess.run(
            args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if probe else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=timeout, check=True,
        )
        return result.stdout or b""
    except subprocess.TimeoutExpired as exc:
        raise ClipError("视频处理超时，请选择更短的视频", 422) from exc
    except subprocess.CalledProcessError as exc:
        raise ClipError("视频无法读取，请使用正常的 MP4 或 MOV 文件", 415) from exc


def _probe(binary: str, path: Path) -> tuple[int, int, float]:
    metadata = _run([
        binary, *_READ, "-show_entries",
        "stream=codec_name,codec_type,width,height,duration,avg_frame_rate,channels:"
        "stream_disposition=attached_pic:format=duration", "-of", "json", "-i", str(path),
    ], 6, probe=True)
    try:
        info = json.loads(metadata)
        videos = [v for v in info["streams"] if v["codec_type"] == "video"]
        audio = [a for a in info["streams"] if a["codec_type"] == "audio"]
        if len(videos) != 1 or len(audio) > 1 or videos[0].get("disposition", {}).get("attached_pic"):
            raise ValueError
        video = videos[0]
        width, height = int(video["width"]), int(video["height"])
        fps = Fraction(video["avg_frame_rate"])
        seconds = float(info["format"]["duration"])
        track = float(video.get("duration", seconds))
        if (video["codec_name"] not in {"h264", "hevc"} or (audio and int(audio[0]["channels"]) > 8)
                or not math.isfinite(seconds) or not math.isfinite(track) or not 0 < fps <= 120):
            raise ValueError
    except (KeyError, ValueError, TypeError, IndexError, ZeroDivisionError, OverflowError) as exc:
        raise ClipError("请使用单个 H.264 或 H.265 短视频", 415) from exc
    if min(width, height) < 32 or max(width, height) > 4096 or width * height > 4096 * 2160:
        raise ClipError("视频尺寸不支持，请选择 4K 以内的视频", 413)
    if min(track, seconds) < 1 or max(track, seconds) > MAX_SECONDS + 0.05 or abs(seconds - track) > 1:
        raise ClipError("请选择 1 至 60 秒的短视频")
    return width, height, seconds


def prepare_clip(upload: UploadPart) -> Clip:
    if len(upload.data) > MAX_BYTES:
        raise ClipError("视频不能超过 20 MB", 413)
    if len(upload.data) < 32 or upload.data[4:8] != b"ftyp":
        raise ClipError("请选择 MP4 或 MOV 格式的视频", 415)
    ffmpeg, probe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not probe:
        raise ClipError("暂时无法处理视频，请稍后再试", 503)
    if not _SLOTS.acquire(blocking=False):
        raise ClipError("视频处理繁忙，请稍后再试", 503)
    try:
        with tempfile.TemporaryDirectory(prefix="moment-clip-") as root:
            source, output, cover = (Path(root) / name for name in ("input.mp4", "clip.mp4", "cover.jpg"))
            source.write_bytes(upload.data)
            _, _, seconds = _probe(probe, source)
            # Bound wall time, frame rate, resolution and output. Never
            # publish the supplied container, its metadata or auxiliary tracks.
            _run([
                ffmpeg, "-nostdin", "-xerror", *_READ, "-i", str(source), "-map", "0:v:0",
                "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
                "-t", "61", "-fs", str(MAX_BYTES), "-filter_threads", "2",
                "-vf", "scale='min(iw,1280)':'min(ih,1280)':force_original_aspect_ratio=decrease:"
                       "force_divisible_by=2,setsar=1,format=yuv420p",
                "-fpsmax", "30", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                "-crf", "23", "-maxrate", "1800k", "-bufsize", "3600k", "-c:a", "aac",
                "-ac", "2", "-b:a", "96k", "-ar", "48000", "-movflags", "+faststart", str(output),
            ], 45)
            if not 32 <= output.stat().st_size <= MAX_BYTES:
                raise ClipError("压缩后的视频仍然过大，请缩短后重试", 413)
            width, height, final_seconds = _probe(probe, output)
            if abs(final_seconds - seconds) > 0.3 or max(width, height) > 1280:
                raise ClipError("视频不完整，请换一个视频重试", 422)
            _run([
                ffmpeg, "-nostdin", *_READ, "-i", str(output), "-map", "0:v:0",
                "-an", "-frames:v", "1", "-threads", "1", "-q:v", "3", str(cover),
            ], 6)
            jpeg = prepare_jpeg(UploadPart("cover.jpg", "image/jpeg", cover.read_bytes()), portrait=False)
            return Clip(output.read_bytes(), jpeg, width, height, max(1, int(final_seconds)))
    except OSError as exc:
        raise ClipError("视频暂时无法处理，请稍后再试", 503) from exc
    finally:
        _SLOTS.release()
