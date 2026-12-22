"""Image storage: validate, re-encode (drops EXIF/GPS and anything hidden in the
file), and keep a few sizes as WebP under ``<data>/media/<kind>/<sha[:2]>/``."""

import hashlib
import io
import threading
import uuid
import warnings
from pathlib import Path

from PIL import Image, ImageOps, ImageStat
from sqlalchemy import select
from sqlalchemy.orm import Session

from polica.config import Settings
from polica.models import Media
from polica.services.errors import InvalidInput

Image.MAX_IMAGE_PIXELS = 50_000_000
# Longest side of each stored size, per kind. Shelf photos keep more detail so that
# the text on book spines stays readable (also for Claude, shelf by shelf).
KIND_SIZES = {
    "cover": {"full": 1600, "400": 400, "200": 200},
    "photo": {"full": 1600, "400": 400, "200": 200},
    "shelf": {"full": 4000, "1600": 1600, "400": 400},
    # Photos of book pages: enough detail for OCR of a cut-out paragraph.
    "page": {"full": 3000, "1600": 1600, "400": 400},
}
SIZES = {size for sizes in KIND_SIZES.values() for size in sizes}
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF", "MPO")
# A decoded photo takes up to 200 MB of memory: only a few at once.
_decoding = threading.BoundedSemaphore(3)
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


def _decode(data: bytes) -> Image.Image:
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidInput("image too large", code="image_too_large")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            img = Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS)
            with _decoding:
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


def _pick_size(kind: str, size: str) -> str:
    """The stored size closest to the one asked for (sizes differ by kind)."""
    sizes = KIND_SIZES.get(kind, {})
    if size in sizes:
        return size
    wanted = sizes.get(size, int(size) if size.isdigit() else 10**6)
    return min(sizes, key=lambda s: abs(sizes[s] - wanted), default="full")


def media_path(settings: Settings, media: Media, size: str) -> Path:
    size = _pick_size(media.kind, size)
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
    corners: list[Point] | None = None,
) -> Media:
    """Store an uploaded (untrusted) image; the same file is stored only once.

    With ``corners`` the quadrilateral they mark is cut out and made rectangular
    first (a book cover photographed at an angle)."""
    if kind not in KIND_SIZES:
        raise InvalidInput("invalid media kind")
    img = _decode(data)
    if corners is not None:
        return store_processed(
            db,
            settings,
            library_id=library_id,
            kind=kind,
            img=straighten(img.convert("RGB"), corners),
        )
    return _store(db, settings, library_id, kind, img, hashlib.sha256(data).hexdigest(), source_url)


def store_processed(
    db: Session, settings: Settings, *, library_id: uuid.UUID, kind: str, img: Image.Image
) -> Media:
    """Store an image the app made itself (e.g. a straightened photo)."""
    sha = hashlib.sha256(img.tobytes() + f"{img.size}{img.mode}".encode()).hexdigest()
    return _store(db, settings, library_id, kind, img, sha, None)


def _store(
    db: Session,
    settings: Settings,
    library_id: uuid.UUID,
    kind: str,
    img: Image.Image,
    sha: str,
    source_url: str | None,
) -> Media:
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
        size_bytes=0,
        source_url=source_url,
    )
    for size, max_side in KIND_SIZES[kind].items():
        path = media_path(settings, media, size)
        path.parent.mkdir(parents=True, exist_ok=True)
        copy = img.copy()
        copy.thumbnail((max_side, max_side * 2 if kind == "cover" else max_side))
        tmp = path.with_suffix(".tmp")
        copy.save(tmp, "WEBP", quality=90 if kind in ("shelf", "page") else 85, method=4)
        tmp.replace(path)
        if size == "full":
            media.width, media.height = copy.width, copy.height
            media.size_bytes = path.stat().st_size
    db.add(media)
    db.flush()
    return media


def open_image(settings: Settings, media: Media, size: str = "full") -> Image.Image:
    """Open a stored image (our own re-encoded file)."""
    with Image.open(media_path(settings, media, size)) as img:
        img.load()
        return img.convert("RGB")


# ---------------------------------------------------------------- photo processing

Point = tuple[float, float]


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting (8x8 is all we need)."""
    n = len(b)
    m = [[*row, b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-12:
            raise InvalidInput("the corners do not form a quadrilateral", field="corners")
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col:
                f = m[r][col] / m[col][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col], strict=True)]
    return [m[i][n] / m[i][i] for i in range(n)]


def perspective_coefficients(src: list[Point], dst: list[Point]) -> list[float]:
    """Coefficients mapping output points ``dst`` to input points ``src`` (Pillow's
    PERSPECTIVE transform works backwards: for each output pixel it samples the input)."""
    a: list[list[float]] = []
    b: list[float] = []
    for (x, y), (u, v) in zip(dst, src, strict=True):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return _solve(a, b)


def _dist(p: Point, q: Point) -> float:
    return float(((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5)


def straighten(img: Image.Image, corners: list[Point], *, max_side: int = 4000) -> Image.Image:
    """Cut out the quadrilateral given by ``corners`` (top-left, top-right,
    bottom-right, bottom-left; fractions of the image size) and make it rectangular."""
    w, h = img.size
    tl, tr, br, bl = [(x * w, y * h) for x, y in corners]
    out_w = max(_dist(tl, tr), _dist(bl, br))
    out_h = max(_dist(tl, bl), _dist(tr, br))
    if out_w < 20 or out_h < 20:
        raise InvalidInput("the selected area is too small", field="corners")
    scale = min(1.0, max_side / max(out_w, out_h))
    out_w, out_h = round(out_w * scale), round(out_h * scale)
    coeffs = perspective_coefficients(
        [tl, tr, br, bl], [(0, 0), (out_w, 0), (out_w, out_h), (0, out_h)]
    )
    return img.transform(
        (out_w, out_h), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC
    )


def enhance(img: Image.Image) -> Image.Image:
    """Balance colours (grey world) and stretch brightness and contrast a little."""
    rgb = img.convert("RGB")
    means = ImageStat.Stat(rgb).mean
    grey = sum(means) / 3
    channels = []
    for band, mean in zip(rgb.split(), means, strict=True):
        factor = grey / max(mean, 1.0)
        channels.append(band.point([min(255, round(v * factor)) for v in range(256)]))
    balanced = Image.merge("RGB", channels)
    return ImageOps.autocontrast(balanced, cutoff=1)
