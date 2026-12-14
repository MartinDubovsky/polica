"""Image storage: validate, re-encode (drops EXIF/GPS and anything hidden in the
file), and keep a few sizes as WebP under ``<data>/media/<kind>/<sha[:2]>/``."""

import hashlib
import io
import uuid
import warnings
from pathlib import Path

from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from polica.config import Settings
from polica.models import Media
from polica.services.errors import InvalidInput

Image.MAX_IMAGE_PIXELS = 50_000_000
SIZES = {"full": 1600, "400": 400, "200": 200}
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF", "MPO"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


def _decode(data: bytes) -> Image.Image:
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidInput("image too large", code="image_too_large")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            img = Image.open(io.BytesIO(data))
            if img.format not in ALLOWED_FORMATS:
                raise InvalidInput("unsupported image format", code="invalid_image")
            img.load()
        except InvalidInput:
            raise
        except Exception as exc:  # Pillow raises many exception types for bad input
            raise InvalidInput("invalid image", code="invalid_image") from exc
    upright: Image.Image = ImageOps.exif_transpose(img)
    return upright.convert("RGBA" if upright.mode in ("RGBA", "LA", "P") else "RGB")


def thumbnail_webp(data: bytes, max_side: int = 400) -> bytes:
    """Decode an untrusted image and return a small re-encoded WebP (not stored)."""
    img = _decode(data)
    img.thumbnail((max_side, max_side))
    out = io.BytesIO()
    img.save(out, "WEBP", quality=80)
    return out.getvalue()


def media_path(settings: Settings, media: Media, size: str) -> Path:
    if size not in SIZES:
        size = "full"
    suffix = "" if size == "full" else f"_{size}"
    return settings.media_dir / media.kind / media.sha256[:2] / f"{media.sha256}{suffix}.webp"


def store_image(
    db: Session,
    settings: Settings,
    *,
    library_id: uuid.UUID,
    kind: str,
    data: bytes,
    source_url: str | None = None,
) -> Media:
    if kind not in ("cover", "photo"):
        raise InvalidInput("invalid media kind")
    img = _decode(data)
    sha = hashlib.sha256(data).hexdigest()
    existing = db.scalar(
        select(Media).where(Media.library_id == library_id, Media.sha256 == sha, Media.kind == kind)
    )
    if existing:
        return existing
    media = Media(
        library_id=library_id,
        kind=kind,
        sha256=sha,
        mime="image/webp",
        width=img.width,
        height=img.height,
        size_bytes=len(data),
        source_url=source_url,
    )
    for size, max_side in SIZES.items():
        path = media_path(settings, media, size)
        path.parent.mkdir(parents=True, exist_ok=True)
        copy = img.copy()
        copy.thumbnail((max_side, max_side * 2 if kind == "cover" else max_side))
        tmp = path.with_suffix(".tmp")
        copy.save(tmp, "WEBP", quality=85, method=4)
        tmp.replace(path)
        if size == "full":
            media.width, media.height = copy.width, copy.height
    db.add(media)
    db.flush()
    return media
