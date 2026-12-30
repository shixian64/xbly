"""Flash-photo transport helpers used by the Web BFF.

The Android client uploads flash photos directly to the app's OSS bucket and
asks ``getAliyunSignature`` to sign the OSS canonical request.  The BFF keeps
that signing response server-side: browsers submit only the image and receive
the final public resource URL.
"""

from __future__ import annotations

import base64
import hashlib
import io
import re
import secrets
import time
import uuid
from dataclasses import dataclass
from email.parser import BytesHeaderParser
from email.policy import default as EMAIL_POLICY
from email.utils import formatdate
from typing import Any, Dict, Iterable, Optional, Tuple
from urllib import error as urllib_error
from urllib import request as urllib_request
from urllib.parse import quote, unquote, urlparse


OSS_BUCKET = "newecs"
OSS_ENDPOINT = "oss-cn-shanghai.aliyuncs.com"
OSS_PUBLIC_ORIGIN = "https://oss.banghua.xin"

# Web-local media uses one image limit for every supported format.  Keeping a
# smaller GIF cap or the old TUIKit-specific ceiling would make the result
# depend on whether the request happened to use the legacy flash-photo route.
MAX_FLASH_GIF_BYTES = 20 * 1024 * 1024
MAX_FLASH_IMAGE_BYTES = 20 * 1024 * 1024
MAX_FLASH_MULTIPART_BYTES = MAX_FLASH_IMAGE_BYTES + 64 * 1024


class FlashPhotoError(ValueError):
    """A safe, user-facing flash-photo validation/transport error."""

    def __init__(self, message: str, *, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass(frozen=True)
class UploadPart:
    filename: str
    content_type: str
    data: bytes


@dataclass(frozen=True)
class ImageInfo:
    extension: str
    content_type: str
    size: int


@dataclass(frozen=True)
class PreparedChatImage:
    filename: str
    extension: str
    content_type: str
    data: bytes
    size: int
    width: int
    height: int


_BOUNDARY_RE = re.compile(
    r'(?:^|;)\s*boundary\s*=\s*(?:"([^"]+)"|([^;\s]+))',
    re.IGNORECASE,
)
_OSS_AUTH_RE = re.compile(
    r"^OSS\s+[A-Za-z0-9._-]{3,128}:[A-Za-z0-9+/=_-]{8,256}$"
)
_KNOWN_OSS_HOSTS = {
    "oss.banghua.xin",
    f"{OSS_BUCKET}.{OSS_ENDPOINT}",
    OSS_ENDPOINT,
}


MAX_CHAT_MEDIA_BYTES = 30 * 1024 * 1024
MAX_CHAT_MEDIA_MULTIPART_BYTES = MAX_CHAT_MEDIA_BYTES + 128 * 1024


def parse_multipart(
    content_type: str,
    body: bytes,
    *,
    label: str = "闪图",
    max_bytes: int = MAX_FLASH_MULTIPART_BYTES,
    max_parts: int = 8,
) -> Tuple[Dict[str, str], UploadPart]:
    """Retain the strict single-file contract of all existing upload routes."""
    fields, files = parse_multipart_files(
        content_type, body, label=label, max_bytes=max_bytes, max_parts=max_parts, max_files=1,
    )
    return fields, files[0]


def parse_multipart_files(
    content_type: str, body: bytes, *, label: str, max_bytes: int, max_parts: int, max_files: int,
    max_field_bytes: int = 1024,
) -> Tuple[Dict[str, str], list[UploadPart]]:
    """Parse bounded FormData. Repeated file parts are opt-in per route."""

    media_type = str(content_type or "").split(";", 1)[0].strip().lower()
    if media_type != "multipart/form-data":
        raise FlashPhotoError(f"{label}上传必须使用 multipart/form-data", status=415)
    if len(body) > max_bytes:
        raise FlashPhotoError(f"{label}文件过大", status=413)

    match = _BOUNDARY_RE.search(str(content_type or ""))
    boundary_text = (match.group(1) or match.group(2)) if match else ""
    try:
        boundary = boundary_text.encode("ascii")
    except UnicodeEncodeError as exc:
        raise FlashPhotoError("multipart boundary 无效") from exc
    if not boundary or len(boundary) > 70 or any(byte < 33 or byte > 126 for byte in boundary):
        raise FlashPhotoError("multipart boundary 无效")

    delimiter = b"--" + boundary
    if not body.startswith(delimiter):
        raise FlashPhotoError("multipart 数据格式无效")
    sections = body.split(delimiter)
    if len(sections) < 3 or not sections[-1].startswith(b"--"):
        raise FlashPhotoError("multipart 数据不完整")

    fields: Dict[str, str] = {}
    uploads: list[UploadPart] = []
    part_count = 0
    for section in sections[1:-1]:
        part_count += 1
        if part_count > max_parts:
            raise FlashPhotoError("multipart 字段过多")
        if not section.startswith(b"\r\n") or not section.endswith(b"\r\n"):
            raise FlashPhotoError("multipart 分段格式无效")
        section = section[2:-2]
        header_blob, separator, payload = section.partition(b"\r\n\r\n")
        if not separator or len(header_blob) > 16 * 1024:
            raise FlashPhotoError("multipart 分段头无效")
        if b"\x00" in header_blob:
            raise FlashPhotoError("multipart 分段头无效")
        try:
            headers = BytesHeaderParser(policy=EMAIL_POLICY).parsebytes(header_blob + b"\r\n")
        except Exception as exc:
            raise FlashPhotoError("multipart 分段头无效") from exc
        if headers.get_content_disposition() != "form-data":
            raise FlashPhotoError("multipart 分段类型无效")
        transfer_encoding = str(headers.get("Content-Transfer-Encoding") or "").strip().lower()
        if transfer_encoding not in {"", "binary", "8bit"}:
            raise FlashPhotoError("不支持的 multipart 传输编码")
        name = str(headers.get_param("name", header="content-disposition") or "").strip()
        filename = headers.get_filename()
        if not name:
            raise FlashPhotoError("multipart 字段缺少名称")

        if filename is not None:
            if name != "file" or len(uploads) >= max_files:
                if max_files == 1:
                    raise FlashPhotoError(f"{label}上传只允许一个 file 字段")
                raise FlashPhotoError(f"{label}最多允许 {max_files} 个 file 字段")
            safe_name = str(filename).replace("\\", "/").rsplit("/", 1)[-1].strip()
            if not safe_name or len(safe_name) > 255 or any(ord(ch) < 32 for ch in safe_name):
                raise FlashPhotoError("文件名无效")
            if len(payload) > MAX_FLASH_IMAGE_BYTES:
                raise FlashPhotoError(f"{label}文件过大", status=413)
            uploads.append(UploadPart(
                filename=safe_name,
                content_type=str(headers.get_content_type() or "application/octet-stream").lower(),
                data=payload,
            ))
            continue

        if name in fields:
            raise FlashPhotoError(f"multipart 字段 {name} 重复")
        if len(payload) > max_field_bytes:
            raise FlashPhotoError(f"multipart 字段 {name} 过长")
        try:
            fields[name] = payload.decode("utf-8").strip()
        except UnicodeDecodeError as exc:
            raise FlashPhotoError(f"multipart 字段 {name} 不是 UTF-8") from exc

    if not uploads:
        raise FlashPhotoError("请选择闪图图片" if label == "闪图" else f"请选择{label}")
    return fields, uploads


def inspect_image(data: bytes) -> ImageInfo:
    """Identify an image from magic bytes; filename/MIME claims are not trusted."""

    size = len(data)
    if size <= 0:
        raise FlashPhotoError("闪图文件为空")
    if size > MAX_FLASH_IMAGE_BYTES:
        raise FlashPhotoError("闪图文件过大", status=413)

    if data.startswith(b"\xff\xd8\xff") and len(data) >= 4:
        extension, content_type = "jpg", "image/jpeg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24 and data[12:16] == b"IHDR":
        extension, content_type = "png", "image/png"
    elif data.startswith((b"GIF87a", b"GIF89a")):
        extension, content_type = "gif", "image/gif"
    elif len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        extension, content_type = "webp", "image/webp"
    else:
        # SVG is intentionally rejected: it is executable markup when served
        # with a permissive content type and is not used by the Android picker.
        raise FlashPhotoError("仅支持 JPEG、PNG、GIF 或 WebP 图片")

    if extension == "gif" and size > MAX_FLASH_GIF_BYTES:
        raise FlashPhotoError("GIF 闪图不能超过 20MB", status=413)
    return ImageInfo(extension=extension, content_type=content_type, size=size)


def validate_peer(value: Any) -> str:
    peer = str(value or "").strip()
    if not peer or len(peer) > 64 or any(ord(ch) < 33 for ch in peer):
        raise FlashPhotoError("聊天对象 UID 无效")
    return peer


def validate_unique_id(value: Any) -> str:
    unique_id = str(value or "").strip()
    if not unique_id or len(unique_id) > 512 or any(ord(ch) < 33 for ch in unique_id):
        raise FlashPhotoError("闪图 uniqueid 无效")
    return unique_id


def _walk_dicts(value: Any) -> Iterable[Dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for nested in value.values():
            if isinstance(nested, (dict, list)):
                yield from _walk_dicts(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from _walk_dicts(nested)


def _oss_authorization(result: Any) -> str:
    candidates = []
    data = getattr(result, "data", None)
    raw = getattr(result, "raw", None)
    if isinstance(data, str):
        candidates.append(data)
    for item in _walk_dicts(data):
        for key in ("authorization", "Authorization", "signature", "sign", "message"):
            if isinstance(item.get(key), str):
                candidates.append(item[key])
    if isinstance(raw, str):
        candidates.append(raw)
    for candidate in candidates:
        value = candidate.strip().strip("\ufeff")
        if "\r" not in value and "\n" not in value and _OSS_AUTH_RE.fullmatch(value):
            return value
    raise FlashPhotoError("OSS 上传授权失败", status=502)


def _object_url(object_key: str) -> str:
    return f"{OSS_PUBLIC_ORIGIN}/{quote(object_key, safe='/._-~')}"


def _object_key(extension: str) -> str:
    month = time.strftime("%Y%m")
    nonce = secrets.randbelow(1_000_000)
    stamp = int(time.time() * 1000)
    return f"images/{month}/{stamp + nonce}.{extension}"


def _signed_oss_request(
    im_api: Any,
    method: str,
    object_key: str,
    *,
    data: Optional[bytes] = None,
    content_type: str = "",
    opener: Any = None,
) -> Tuple[int, Dict[str, str]]:
    date = formatdate(usegmt=True)
    content_md5 = ""
    headers = {"Date": date}
    if data is not None:
        content_md5 = base64.b64encode(hashlib.md5(data).digest()).decode("ascii")
        headers.update(
            {
                "Content-Type": content_type,
                "Content-MD5": content_md5,
                "Content-Length": str(len(data)),
            }
        )
    canonical = (
        f"{method}\n{content_md5}\n{content_type}\n{date}\n"
        f"/{OSS_BUCKET}/{object_key}"
    )
    signature_result = im_api.aliyun_signature(canonical)
    if not getattr(signature_result, "ok", False):
        raise FlashPhotoError("OSS 上传授权失败", status=502)
    headers["Authorization"] = _oss_authorization(signature_result)

    target = f"https://{OSS_BUCKET}.{OSS_ENDPOINT}/{quote(object_key, safe='/._-~')}"
    req = urllib_request.Request(target, data=data, headers=headers, method=method)
    open_url = opener or urllib_request.urlopen
    try:
        with open_url(req, timeout=45) as response:
            status_value = getattr(response, "status", None)
            if status_value is None:
                status_value = response.getcode()
            status = int(status_value)
            response_headers = {str(k): str(v) for k, v in response.headers.items()}
            # Consume at most a tiny response. PUT/DELETE normally return no
            # body; this also ensures the connection can be reused/closed.
            response.read(4096)
    except urllib_error.HTTPError as exc:
        try:
            exc.read(4096)
        except Exception:
            pass
        raise FlashPhotoError("OSS 上传失败", status=502) from exc
    except Exception as exc:
        raise FlashPhotoError("OSS 上传失败", status=502) from exc
    if status < 200 or status >= 300:
        raise FlashPhotoError("OSS 上传失败", status=502)
    return status, response_headers


def _is_avif_magic(data: bytes) -> bool:
    return (
        len(data) >= 16
        and data[4:8] == b"ftyp"
        and (b"avif" in data[8:32].lower() or b"avis" in data[8:32].lower())
    )


def _safe_chat_image_filename(raw_name: str, extension: str) -> str:
    cleaned = str(raw_name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    cleaned = "".join(ch for ch in cleaned if ord(ch) >= 32 and ch not in {'"', "'", ";"})
    stem = cleaned.rsplit(".", 1)[0].strip() if "." in cleaned else cleaned
    if not stem:
        stem = f"image-{int(time.time() * 1000)}"
    return f"{stem[:180]}.{extension}"


def prepare_chat_image_upload(upload: UploadPart) -> PreparedChatImage:
    """Validate and normalize a chat image upload, transcoding AVIF for APK compatibility."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    Image.MAX_IMAGE_PIXELS = 40_000_000
    data = bytes(upload.data or b"")
    size = len(data)
    if size <= 0:
        raise FlashPhotoError("图片文件为空", status=400)
    if size > MAX_FLASH_IMAGE_BYTES:
        raise FlashPhotoError("图片文件过大", status=413)

    is_avif = _is_avif_magic(data)
    if is_avif:
        extension, content_type = "avif", "image/avif"
    elif data.startswith(b"\xff\xd8\xff") and size >= 4:
        extension, content_type = "jpg", "image/jpeg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n") and size >= 24 and data[12:16] == b"IHDR":
        extension, content_type = "png", "image/png"
    elif data.startswith((b"GIF87a", b"GIF89a")):
        extension, content_type = "gif", "image/gif"
    elif size >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        extension, content_type = "webp", "image/webp"
    else:
        raise FlashPhotoError("仅支持 JPEG、PNG、GIF、WebP 或 AVIF 图片", status=400)

    try:
        with Image.open(io.BytesIO(data)) as img:
            raw_w, raw_h = img.size
            if raw_w <= 0 or raw_h <= 0 or (raw_w * raw_h) > 40_000_000:
                raise FlashPhotoError("图片尺寸无效或像素过大", status=400)
            orientation = 1
            try:
                orientation = int(img.getexif().get(274, 1) or 1)
            except Exception:
                orientation = 1
            width, height = (raw_h, raw_w) if orientation in {5, 6, 7, 8} else (raw_w, raw_h)
            if is_avif:
                transposed = ImageOps.exif_transpose(img)
                has_alpha = (
                    transposed.mode in {"RGBA", "LA"}
                    or (transposed.mode == "P" and "transparency" in transposed.info)
                )
                out = io.BytesIO()
                if has_alpha:
                    transposed.convert("RGBA").save(out, format="PNG", optimize=True)
                    extension, content_type = "png", "image/png"
                else:
                    transposed.convert("RGB").save(out, format="JPEG", quality=90, optimize=True)
                    extension, content_type = "jpg", "image/jpeg"
                data = out.getvalue()
                size = len(data)
                width, height = transposed.size
                if size <= 0 or size > MAX_FLASH_IMAGE_BYTES:
                    raise FlashPhotoError("图片转换后超过大小限制", status=413)
    except FlashPhotoError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise FlashPhotoError("图片文件无法解析或已损坏", status=400) from exc

    return PreparedChatImage(
        filename=_safe_chat_image_filename(upload.filename, extension),
        extension=extension,
        content_type=content_type,
        data=data,
        size=size,
        width=int(width),
        height=int(height),
    )


def upload_chat_image_oss(
    im_api: Any,
    prepared: PreparedChatImage,
    *,
    opener: Any = None,
) -> Dict[str, Any]:
    """Fallback OSS uploader producing APK v162 chat image paths and WebP thumbnails."""
    day_prefix = time.strftime("%Y/%m/%d")
    stem = uuid.uuid4().hex
    object_key = f"uploads/chat/images/{day_prefix}/{stem}.{prepared.extension}"
    _signed_oss_request(
        im_api,
        "PUT",
        object_key,
        data=prepared.data,
        content_type=prepared.content_type,
        opener=opener,
    )
    primary_url = _object_url(object_key)
    thumbnail_url = primary_url
    versions: Dict[str, str] = {}
    if prepared.extension != "gif":
        try:
            from PIL import Image, ImageOps

            with Image.open(io.BytesIO(prepared.data)) as img:
                thumb = ImageOps.exif_transpose(img)
                if max(thumb.size) > 1280:
                    thumb.thumbnail((1280, 1280))
                if thumb.mode not in {"RGB", "RGBA"}:
                    thumb = thumb.convert("RGBA" if "A" in thumb.mode else "RGB")
                buf = io.BytesIO()
                thumb.save(buf, format="WEBP", quality=30)
                thumb_bytes = buf.getvalue()
            if 0 < len(thumb_bytes) <= MAX_FLASH_IMAGE_BYTES:
                thumb_key = f"uploads/chat/images/{day_prefix}/{stem}_q30.webp"
                _signed_oss_request(
                    im_api,
                    "PUT",
                    thumb_key,
                    data=thumb_bytes,
                    content_type="image/webp",
                    opener=opener,
                )
                thumbnail_url = _object_url(thumb_key)
                versions["_q30"] = thumbnail_url
        except Exception:
            thumbnail_url = primary_url
    return {
        "path": object_key,
        "url": primary_url,
        "thumbnailUrl": thumbnail_url,
        "thumbnail_url": thumbnail_url,
        "mimeType": prepared.content_type,
        "content_type": prepared.content_type,
        "fileName": prepared.filename,
        "size": prepared.size,
        "width": prepared.width,
        "height": prepared.height,
        "versions": versions,
    }


def upload_image(im_api: Any, data: bytes, *, opener: Any = None) -> Dict[str, Any]:
    info = inspect_image(data)
    object_key = _object_key(info.extension)
    _status, headers = _signed_oss_request(
        im_api,
        "PUT",
        object_key,
        data=data,
        content_type=info.content_type,
        opener=opener,
    )
    return {
        "path": object_key,
        "url": _object_url(object_key),
        "content_type": info.content_type,
        "size": info.size,
        "etag": str(headers.get("ETag") or headers.get("Etag") or "").strip('"'),
    }


def upload_moment_video(im_api: Any, mp4: bytes, *, opener: Any = None) -> str:
    """Accept only the service-prepared MP4; never a browser object key."""
    if len(mp4) > MAX_FLASH_IMAGE_BYTES or mp4[4:8] != b"ftyp":
        raise FlashPhotoError("视频文件无效")
    key = f"video/{time.strftime('%Y%m')}/{uuid.uuid4().hex}.mp4"
    _signed_oss_request(im_api, "PUT", key, data=mp4, content_type="video/mp4", opener=opener)
    return key


def upload_voice_intro(im_api: Any, mp3: bytes, *, opener: Any = None) -> str:
    """Only an already sanitized, server-encoded profile recording is accepted."""
    if not mp3 or len(mp3) > 1024 * 1024:
        raise FlashPhotoError("语音文件大小无效")
    key = f"audio/{time.strftime('%Y%m')}/{uuid.uuid4().hex}.mp3"
    _signed_oss_request(im_api, "PUT", key, data=mp3, content_type="audio/mpeg", opener=opener)
    return key


def delete_image(im_api: Any, object_key: str, *, opener: Any = None) -> bool:
    """Best-effort cleanup for an upload whose business send was rejected."""

    try:
        _signed_oss_request(im_api, "DELETE", object_key, opener=opener)
        return True
    except Exception:
        return False


def _safe_oss_path(value: Any) -> str:
    raw = str(value or "").strip().strip('"')
    if not raw or len(raw) > 2048 or any(ord(ch) < 32 for ch in raw):
        return ""
    if raw.startswith("//"):
        return ""
    parsed = urlparse(raw)
    if parsed.scheme or parsed.netloc:
        if parsed.scheme != "https" or (parsed.hostname or "").lower() not in _KNOWN_OSS_HOSTS:
            return ""
        path = parsed.path
        if (parsed.hostname or "").lower() == OSS_ENDPOINT:
            # Path-style OSS URLs may include /newecs/ before the object key.
            prefix = f"/{OSS_BUCKET}/"
            if path.startswith(prefix):
                path = path[len(prefix) - 1 :]
        raw = path
    raw = unquote(raw).replace("\\", "/").lstrip("/")
    if not raw or raw.endswith("/") or len(raw.encode("utf-8")) > 1023:
        return ""
    parts = raw.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return ""
    if parts[0] != "images" or not re.search(
        r"\.(?:jpe?g|png|gif|webp)$", parts[-1], re.IGNORECASE
    ):
        return ""
    return "/".join(parts)


def result_photo(result: Any) -> Dict[str, str]:
    """Normalize both active and legacy GetflashphotoTencent response shapes."""

    data = getattr(result, "data", None)
    candidates = []
    if isinstance(data, str):
        candidates.append(data)
    for item in _walk_dicts(data):
        for key in ("photourl", "photo_url", "url", "path", "message"):
            if item.get(key) not in (None, ""):
                candidates.append(item[key])
    for candidate in candidates:
        path = _safe_oss_path(candidate)
        if path:
            return {"path": path, "url": _object_url(path)}
    return {"path": "", "url": ""}


def photo_from_path(value: Any) -> Dict[str, str]:
    """Rebuild a previously validated OSS flash-photo result."""

    path = _safe_oss_path(value)
    if not path:
        return {"path": "", "url": ""}
    return {"path": path, "url": _object_url(path)}


def result_value(result: Any, *keys: str) -> str:
    data = getattr(result, "data", None)
    for item in _walk_dicts(data):
        for key in keys:
            if item.get(key) not in (None, ""):
                return str(item[key])
    return ""
