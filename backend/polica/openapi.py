"""Write the OpenAPI schema to a file: ``python -m polica.openapi out.json``.

Used to generate the typed TypeScript client of the frontend. The app is built
against a throw-away data directory, so nothing outside it is touched.
"""

import json
import sys
import tempfile
from pathlib import Path

from polica.app import create_app
from polica.config import Settings


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python -m polica.openapi <output.json>")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        settings = Settings(
            data_dir=root / "data",
            library_dir=root / "library",
            backup_dir=root / "backups",
            dropin_dir=root / "dropin",
            log_to_file=False,
            log_level="WARNING",
        )
        schema = create_app(settings).openapi()
    Path(sys.argv[1]).write_text(json.dumps(schema, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
