"""Encryption of secrets stored in the database (API keys entered in the UI).

The key is a random 256-bit file in ``<data_dir>/config/secret.key``, created
on first use and readable only by the app. Backups contain the database but
not this file, so a backup alone does not give away the secrets; after a
restore on another server without the key, the secrets read as missing and
have to be entered again.
"""

import base64
import logging
import os
import secrets
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

log = logging.getLogger(__name__)

PREFIX = "v1:"
KEY_FILE = Path("config") / "secret.key"


class SecretBox:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / KEY_FILE
        self._key: bytes | None = None

    def _load(self) -> bytes:
        if self._key is not None:
            return self._key
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            key = secrets.token_bytes(32)
            # exclusive create: two workers starting at once keep one key
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                pass
            else:
                with os.fdopen(fd, "wb") as f:
                    f.write(key)
        key = self.path.read_bytes()
        if len(key) != 32:
            raise ValueError("the secret key file is damaged")
        self._key = key
        return key

    def seal(self, name: str, value: str) -> str:
        nonce = secrets.token_bytes(12)
        sealed = AESGCM(self._load()).encrypt(nonce, value.encode(), name.encode())
        return PREFIX + base64.b64encode(nonce + sealed).decode()

    def open(self, name: str, token: str) -> str | None:
        """The secret, or None when it cannot be read (another key, damaged)."""
        if not token.startswith(PREFIX):
            return None
        try:
            raw = base64.b64decode(token[len(PREFIX) :], validate=True)
            return AESGCM(self._load()).decrypt(raw[:12], raw[12:], name.encode()).decode()
        except InvalidTag, ValueError:
            log.warning("a stored secret cannot be decrypted", extra={"setting": name})
            return None
