"""Application version.

Polica uses calendar versioning: ``YYYY.MM.DD`` or ``YYYY.MM.DD.N``. The release
build sets ``POLICA_VERSION``; development builds report ``dev``.
"""

import os
import re

CALVER_RE = re.compile(r"^\d{4}\.\d{2}\.\d{2}(\.\d+)?$")


def get_version() -> str:
    value = os.environ.get("POLICA_VERSION", "").strip()
    if value and CALVER_RE.match(value):
        return value
    return "dev"
