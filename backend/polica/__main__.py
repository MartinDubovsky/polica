"""Run the server: ``python -m polica`` (or an admin command, see ``cli``)."""

import sys
import tempfile

import uvicorn

from polica import cli
from polica.config import get_settings


def main() -> None:
    settings = get_settings()
    # Large uploads wait on the data disk, not in a small in-memory /tmp.
    uploads = settings.data_dir / "tmp"
    uploads.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(uploads)
    uvicorn.run(
        "polica.app:create_app",
        factory=True,
        host="0.0.0.0",  # noqa: S104 - inside the container; exposure is controlled by Docker
        port=settings.port,
        proxy_headers=False,
        log_config=None,
        server_header=False,
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(cli.run(sys.argv[1:]))
    main()
