"""Image boundary for account uploads. No local files or private Web assets."""
from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from .flash_photo import UploadPart

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_BODY_BYTES = MAX_FILE_BYTES + 32 * 1024
MAX_PIXELS = 16_000_000
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")


class ImageInputError(ValueError):
    def __init__(self, message: str, status: int = 400):
        self.status = status
        super().__init__(message)


def prepare_jpeg(part: UploadPart, *, portrait: bool) -> bytes:
    """Validate before decoding, orient, constrain size and remove metadata."""
    if not part.data or len(part.data) > MAX_FILE_BYTES:
        raise ImageInputError("请选择 8 MB 以内的图片", 413)
    try:
        with Image.open(BytesIO(part.data), formats=ALLOWED_FORMATS) as source:
            if source.width * source.height > MAX_PIXELS or max(source.size) > 8192:
                raise ImageInputError("图片尺寸过大，请先缩小", 413)
            if min(source.size) < 32:
                raise ImageInputError("图片太小，请选择至少 32 × 32 像素的图片")
            if getattr(source, "is_animated", False):
                raise ImageInputError("请选择静态图片")
            source.verify()
        with Image.open(BytesIO(part.data), formats=ALLOWED_FORMATS) as source:
            if source.format == "JPEG":
                source.draft("RGB", (1024, 1024) if portrait else (1920, 1920))
            image = ImageOps.exif_transpose(source)
            if portrait:
                side = min(image.size)
                x, y = (image.width - side) // 2, (image.height - side) // 2
                image = image.crop((x, y, x + side, y + side))
            maximum = 768 if portrait else 1920
            image.thumbnail((maximum, maximum), Image.Resampling.LANCZOS)
            rgba = image.convert("RGBA")
            flattened = Image.new("RGB", image.size, "white")
            flattened.paste(rgba, mask=rgba.getchannel("A"))
            with BytesIO() as output:
                flattened.save(output, "JPEG", quality=92, optimize=True)
                return output.getvalue()
    except ImageInputError:
        raise
    except Image.DecompressionBombError as exc:
        raise ImageInputError("图片尺寸过大，请先缩小", 413) from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, OverflowError) as exc:
        raise ImageInputError("请使用可正常打开的 JPG、PNG 或 WebP 图片", 415) from exc
