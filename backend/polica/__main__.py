"""Run the server: ``python -m polica``."""

import uvicorn


def main() -> None:
    uvicorn.run(
        "polica.app:create_app",
        factory=True,
        host="0.0.0.0",  # noqa: S104 - inside the container; exposure is controlled by Docker
        port=8000,
        proxy_headers=False,
        log_config=None,
        server_header=False,
    )


if __name__ == "__main__":
    main()
