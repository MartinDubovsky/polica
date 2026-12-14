"""Text recognition (OCR) of page photos with Tesseract.

Tesseract runs as a subprocess with fixed arguments: the image goes in on stdin,
the text comes back on stdout, languages come from an allow-list. No shell, no
temporary files, a time limit, and at most ``MAX_PARALLEL`` runs at once so that
OCR cannot starve the server.
"""

import functools
import io
import os
import re
import shutil
import subprocess
import threading

from PIL import Image, ImageOps

from polica.services.errors import RateLimited, Unavailable, UpstreamError

# UI language code -> Tesseract traineddata name
LANGUAGES = {"sk": "slk", "cs": "ces", "en": "eng", "de": "deu", "es": "spa"}
TIMEOUT_SECONDS = 60
MAX_PARALLEL = 2
WAIT_SECONDS = 20
MIN_SIDE = 1200  # small cut-outs are enlarged: Tesseract likes ~30 px tall letters
MAX_SIDE = 4000

_slots = threading.BoundedSemaphore(MAX_PARALLEL)


@functools.cache
def _binary() -> str | None:
    return shutil.which("tesseract")


@functools.cache
def installed_languages() -> frozenset[str]:
    """Languages (UI codes) Tesseract can read on this server; empty without Tesseract."""
    binary = _binary()
    if binary is None:
        return frozenset()
    try:
        out = subprocess.run(  # noqa: S603 (fixed arguments)
            [binary, "--list-langs"], capture_output=True, timeout=10, check=False
        ).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return frozenset()
    names = {line.strip() for line in out.splitlines()}
    return frozenset(code for code, name in LANGUAGES.items() if name in names)


def _prepare(img: Image.Image) -> bytes:
    gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
    longest = max(gray.size)
    if longest < MIN_SIDE:
        factor = min(3.0, MIN_SIDE / longest)
        gray = gray.resize(
            (round(gray.width * factor), round(gray.height * factor)), Image.Resampling.LANCZOS
        )
    elif longest > MAX_SIDE:
        gray.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    gray.save(out, "PNG")
    return out.getvalue()


_SENTENCE_END = re.compile(r"[.!?…:;\"'»«“”„)\]]$")


def tidy(text: str) -> str:
    """Join lines of a paragraph and words split at the end of a line.

    A blank line in the middle of a sentence (the previous block does not end
    a sentence and the next one starts in lower case) is OCR noise, not a new
    paragraph, so the two blocks are joined too.
    """
    text = text.replace("\f", "").replace("\r", "")
    paragraphs = re.split(r"\n\s*\n", text)
    out: list[str] = []
    for para in paragraphs:
        para = re.sub(r"(\w)[-­]\n(\w)", r"\1\2", para.strip())
        para = re.sub(r"[ \t]*\n[ \t]*", " ", para)
        para = re.sub(r"[ \t]{2,}", " ", para)
        if not para:
            continue
        if out and not _SENTENCE_END.search(out[-1]) and para[0].islower():
            out[-1] += " " + para
        else:
            out.append(para)
    return "\n\n".join(out)


def recognize(img: Image.Image, languages: list[str]) -> str:
    """Text on the image, in the given languages (UI codes, first is preferred)."""
    binary = _binary()
    available = installed_languages()
    if binary is None or not available:
        raise Unavailable("OCR is not installed on this server", code="ocr_unavailable")
    codes = [LANGUAGES[code] for code in dict.fromkeys(languages) if code in available]
    if not codes:
        codes = [LANGUAGES["en" if "en" in available else sorted(available)[0]]]
    data = _prepare(img)
    if not _slots.acquire(timeout=WAIT_SECONDS):
        raise RateLimited("OCR is busy, try again in a moment", code="ocr_busy")
    try:
        result = subprocess.run(  # noqa: S603 (fixed arguments, allow-listed languages)
            [binary, "stdin", "stdout", "-l", "+".join(codes), "--psm", "3"],
            input=data,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            env={"PATH": os.environ.get("PATH", ""), "OMP_THREAD_LIMIT": "1"},
        )
    except subprocess.TimeoutExpired:
        raise UpstreamError("OCR took too long", code="ocr_failed") from None
    except OSError:
        raise Unavailable("OCR could not start", code="ocr_unavailable") from None
    finally:
        _slots.release()
    if result.returncode != 0:
        raise UpstreamError("OCR failed", code="ocr_failed")
    return tidy(result.stdout.decode("utf-8", "replace"))
