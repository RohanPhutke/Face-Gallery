from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from PIL import ExifTags, Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

_EXIF_DATETIME_ORIGINAL = 36867
_EXIF_DATETIME = 306


class ImageProcessingError(Exception):
    """Raised when an image file cannot be decoded or converted."""


@dataclass
class ProcessedImageResult:
    width: int
    height: int
    taken_at: datetime | None
    thumbnail_bytes: bytes
    thumbnail_mime_type: str = "image/jpeg"


def _parse_exif_datetime(raw_value: object) -> datetime | None:
    if not isinstance(raw_value, str):
        return None
    cleaned = raw_value.strip().replace("\x00", "")
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d"):
        try:
            return datetime.strptime(cleaned, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _extract_taken_at(image: Image.Image) -> datetime | None:
    try:
        exif = image.getexif()
    except Exception:
        return None
    if not exif:
        return None

    for tag_id in (_EXIF_DATETIME_ORIGINAL, _EXIF_DATETIME):
        if tag_id in exif:
            parsed = _parse_exif_datetime(exif[tag_id])
            if parsed is not None:
                return parsed

    # Check ExifIFD sub-table if present
    try:
        exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
        for tag_id in (_EXIF_DATETIME_ORIGINAL, _EXIF_DATETIME):
            if tag_id in exif_ifd:
                parsed = _parse_exif_datetime(exif_ifd[tag_id])
                if parsed is not None:
                    return parsed
    except Exception:
        pass
    return None


def process_image_file(file_path: Path, thumbnail_max_size: int = 640) -> ProcessedImageResult:
    """Validate an image, extract dimensions & EXIF timestamp, and generate a JPEG thumbnail."""
    try:
        with Image.open(file_path) as img:
            taken_at = _extract_taken_at(img)
            oriented = ImageOps.exif_transpose(img)
            width, height = oriented.size

            rgb_img = oriented.convert("RGB") if oriented.mode != "RGB" else oriented.copy()
            rgb_img.thumbnail((thumbnail_max_size, thumbnail_max_size), Image.Resampling.LANCZOS)

            buf = BytesIO()
            rgb_img.save(buf, format="JPEG", quality=85, optimize=True)
            return ProcessedImageResult(
                width=width,
                height=height,
                taken_at=taken_at,
                thumbnail_bytes=buf.getvalue(),
            )
    except Exception as exc:
        raise ImageProcessingError(f"Failed to process image '{file_path.name}': {exc}") from exc


def crop_face_thumbnail(
    image_path: Path,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    output_size: int = 320,
    padding_ratio: float = 0.28,
) -> bytes:
    """Crop a square face avatar directly from a gallery photo using Immich bounding coordinates."""
    try:
        with Image.open(image_path) as img:
            oriented = ImageOps.exif_transpose(img)
            img_w, img_h = oriented.size
            box_w = max(1, x2 - x1)
            box_h = max(1, y2 - y1)
            side = int(max(box_w, box_h) * (1.0 + 2 * padding_ratio))
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2

            left = max(0, cx - side // 2)
            top = max(0, cy - side // 2)
            right = min(img_w, left + side)
            bottom = min(img_h, top + side)

            # Re-adjust if clamped on right/bottom edge
            left = max(0, right - side)
            top = max(0, bottom - side)

            cropped = oriented.crop((left, top, right, bottom))
            rgb_crop = cropped.convert("RGB") if cropped.mode != "RGB" else cropped
            rgb_crop.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)

            buf = BytesIO()
            rgb_crop.save(buf, format="JPEG", quality=88, optimize=True)
            return buf.getvalue()
    except Exception as exc:
        raise ImageProcessingError(f"Failed to crop face thumbnail from '{image_path.name}': {exc}") from exc
