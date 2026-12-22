"""PDF: document info, page count, first page as the cover, an ISBN from the text."""

import base64
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from polica.files.probe import FileProblem, Probe, clean, isbn_in_text, names, year

TIMEOUT_SECONDS = 90
WORKER = Path(__file__).with_name("pdf_worker.py")

# Titles left behind by word processors and scanners
_JUNK = re.compile(
    r"^(untitled|unknown|bez n[aá]zvu|microsoft (word|powerpoint)\b.*|dokument\d*|document\d*"
    r"|.*\.(docx?|odt|rtf|indd|qxd|pdf|tex|dvi))$",
    re.I,
)


def read(path: Path) -> Probe:
    try:
        result = subprocess.run(  # noqa: S603 (fixed program; the path is an argument)
            [sys.executable, "-I", str(WORKER), str(path)],
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            env={},
        )
        if result.returncode != 0:
            raise FileProblem("damaged")
        data: dict[str, Any] = json.loads(result.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        raise FileProblem("damaged") from e
    if "error" in data:
        raise FileProblem(str(data["error"]))
    info = data.get("info") or {}
    p = Probe(format="pdf", page_count=data.get("pages") or None)
    title = clean(info.get("Title"))
    if title and len(title) > 2 and not _JUNK.match(title):
        p.title = title
        p.authors = names(info.get("Author"))
    # The creation date says when the file was made, not when the book was published:
    # a year is taken only from the text of the imprint.
    text = data.get("text") or ""
    p.text_isbn = isbn_in_text(text)
    if m := re.search(r"(?:©|\(c\)|copyright)[^\n]{0,60}?\b((?:19|20)\d{2})\b", text, re.I):
        p.year = year(m.group(1))
    if data.get("cover"):
        p.cover = base64.b64decode(data["cover"])
    return p
