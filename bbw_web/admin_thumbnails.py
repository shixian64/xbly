"""Small, ephemeral previews of authorized private archive images."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from io import BytesIO
from threading import BoundedSemaphore
from typing import Any

from fastapi import HTTPException
from PIL import Image, ImageOps

from bbw_prod.chat_retention import FLASH_TYPES

_MAX_BYTES = 20 * 1024 * 1024
_MAX_PIXELS = 16_000_000
_EDGE = 160
_SLOTS = BoundedSemaphore(3)
_FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "BMP")


@dataclass(frozen=True, repr=False)
class ThumbnailSource:
    bucket: str
    key: str
    size: int
    digest: str


def can_thumbnail(media: Any, message_type: str = "") -> bool:
    kind = str(media.kind or "").lower()
    metadata = media.extra_data or {}
    reported = str(metadata.get("reported_kind") or "").lower()
    mime = str(media.content_type or "").partition(";")[0].strip().lower()
    if (
        metadata.get("flash_id") or metadata.get("flash_unique_id")
        or str(metadata.get("flash") or "").lower() in {"true", "1"}
    ):
        return False
    if FLASH_TYPES.intersection((kind, reported, message_type.lower())):
        return False
    if not 0 < media.size_bytes <= _MAX_BYTES:
        return False
    return mime in {"image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif", "image/bmp"} or (
        kind == "image" and mime in ("", "application/octet-stream")
    )


def _first_frame(data: bytes) -> bytes:
    # Decode only raster images, shrink JPEGs before expanding pixels, and
    # flatten onto a fresh canvas so no EXIF, GPS or comments are returned.
    with Image.open(BytesIO(data), formats=_FORMATS) as image:
        if image.format == "JPEG":
            image.draft("RGB", (_EDGE, _EDGE))
        if image.width * image.height > _MAX_PIXELS or max(image.size) > 16384:
            raise ValueError("image dimensions exceed thumbnail budget")
        image.thumbnail((_EDGE, _EDGE), Image.Resampling.LANCZOS)
        frame = ImageOps.exif_transpose(image).convert("RGBA")
        canvas = Image.new("RGB", frame.size, "white")
        canvas.paste(frame, mask=frame.getchannel("A"))
        with BytesIO() as output:
            canvas.save(output, "JPEG", quality=84)
            return output.getvalue()


def render_thumbnail(persistence: Any, source: ThumbnailSource) -> bytes:
    """No provider URL, filesystem path, cache entry or database session here."""
    if not _SLOTS.acquire(timeout=2):
        raise HTTPException(503, "preview is busy")
    try:
        try:
            storage = persistence.get_r2_storage()
            if storage.bucket != source.bucket:
                raise ValueError("bucket mismatch")
            data = storage.get_bytes(source.key, max_bytes=source.size)
        except Exception:
            raise HTTPException(503, "media storage is temporarily unavailable") from None
        if not data or len(data) != source.size or hashlib.sha256(data).hexdigest() != source.digest:
            raise HTTPException(404, "media object is not available")
        try:
            return _first_frame(data)
        except (OSError, SyntaxError, ValueError, OverflowError, Image.DecompressionBombError):
            raise HTTPException(415, "unsupported preview image") from None
    finally:
        _SLOTS.release()
