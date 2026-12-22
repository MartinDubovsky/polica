"""Runtime configuration.

Values come from environment variables prefixed with ``POLICA_`` (or a ``.env``
file in development). Secrets can also be passed as files via
``POLICA_<NAME>_FILE`` (Docker secrets).
"""

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRET_FIELDS = ("google_books_api_key", "smtp_password", "setup_code")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="POLICA_", env_file=".env", extra="ignore")

    # Storage
    data_dir: Path = Path("/data")
    library_dir: Path = Path("/library")
    backup_dir: Path = Path("/backups")
    dropin_dir: Path = Path("/dropin")
    log_dir: Path | None = None  # defaults to <data_dir>/logs
    static_dir: Path | None = None  # built frontend; served at "/"

    # HTTP
    port: int = Field(default=8080, ge=1, le=65535)
    public_url: str = "http://localhost:8080"
    # The header a trusted reverse proxy puts the visitor's address in, for login
    # limits: "CF-Connecting-IP" behind Cloudflare, "X-Real-IP" or "X-Forwarded-For"
    # behind others. Leave empty when the app is reached directly: anyone can send it.
    client_ip_header: str | None = None
    # The one-time code for creating the first account. Random and printed to the log
    # by default; set it only to automate the first run.
    setup_code: str | None = None
    # Cookies over HTTPS only; by default when public_url is an https address.
    cookie_secure: bool | None = None
    session_days: int = Field(default=30, ge=1, le=365)
    expose_api_docs: bool = False

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_to_file: bool = True

    # Login protection
    login_max_failures: int = Field(default=5, ge=1)
    login_lockout_minutes: int = Field(default=15, ge=1)

    # Metadata providers
    google_books_enabled: bool = True
    google_books_api_key: str | None = None
    open_library_enabled: bool = True
    # Obálky knih answers only registered libraries (IP address); off by default
    obalky_knih_enabled: bool = False
    metadata_contact: str | None = None  # contact shown in User-Agent (Open Library asks for it)
    http_timeout_seconds: float = Field(default=10.0, gt=0, le=60)

    # Proposals and MCP
    proposal_expire_days: int = Field(default=90, ge=7, le=3650)
    mcp_enabled: bool = True
    mcp_access_token_minutes: int = Field(default=60, ge=5, le=1440)
    mcp_refresh_token_days: int = Field(default=30, ge=1, le=365)
    mcp_requests_per_minute: int = Field(default=120, ge=10, le=10000)

    # Import of a library export (an upload through Cloudflare is limited to 100 MB)
    import_max_mb: int = Field(default=2048, ge=1, le=65536)

    # Ebook and audiobook files: the largest upload, and how often /dropin is checked
    file_max_mb: int = Field(default=4096, ge=1, le=65536)
    dropin_enabled: bool = True
    dropin_seconds: int = Field(default=30, ge=5, le=3600)

    # Time zone for schedules (IANA name, e.g. Europe/Bratislava)
    timezone: str = "UTC"

    # Backups
    backup_enabled: bool = True
    backup_time: str = "03:30"  # local time in `timezone`, HH:MM
    backup_keep_daily: int = Field(default=7, ge=1, le=365)
    backup_keep_weekly: int = Field(default=4, ge=0, le=520)
    backup_keep_monthly: int = Field(default=12, ge=0, le=600)
    backup_include_library: bool = False  # ebook/audiobook files can be large

    # Email (optional)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True
    notify_time: str = "08:00"  # daily email digest, local time in `timezone`

    @field_validator("public_url")
    @classmethod
    def _strip_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @model_validator(mode="after")
    def _cookies(self) -> Self:
        if self.cookie_secure is None:
            self.cookie_secure = self.public_url.startswith("https://")
        return self

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError(f"unknown time zone {v!r}") from e
        return v

    @field_validator("backup_time", "notify_time")
    @classmethod
    def _hh_mm(cls, v: str) -> str:
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
            raise ValueError("time must be HH:MM")
        return v

    @property
    def database_path(self) -> Path:
        return self.data_dir / "polica.db"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    @property
    def effective_log_dir(self) -> Path:
        return self.log_dir or self.data_dir / "logs"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.media_dir, self.backup_dir, self.effective_log_dir):
            d.mkdir(parents=True, exist_ok=True)


def _load_secret_files() -> None:
    for name in _SECRET_FIELDS:
        env = f"POLICA_{name.upper()}"
        file_env = f"{env}_FILE"
        path = os.environ.get(file_env)
        if path and env not in os.environ:
            os.environ[env] = Path(path).read_text(encoding="utf-8").strip()


@lru_cache
def get_settings() -> Settings:
    _load_secret_files()
    return Settings()
