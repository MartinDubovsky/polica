"""Integrations set by the instance administrator in the UI: book catalogues.

The environment (and Docker secret files) still decides first: a setting given
there is shown as "set on the server" and cannot be changed in the UI. Secrets
(API keys) are encrypted in the database (``SecretBox``) and never leave the
server again: the UI sees only whether a key is set and its last characters.
Email (SMTP) is configured only in the environment.
"""

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from polica.config import Settings
from polica.metadata.http import SafeHttp
from polica.metadata.providers import GoogleBooks, ObalkyKnih, OpenLibrary
from polica.models import InstanceSetting
from polica.secret_box import SecretBox
from polica.services.context import Ctx
from polica.services.errors import Conflict, Forbidden, InvalidInput, ServiceError

log = logging.getLogger(__name__)

Kind = Literal["bool", "text", "secret"]
Source = Literal["env", "ui", "default"]
Provider = Literal["google_books", "open_library", "obalky_knih"]


@dataclass(frozen=True)
class Field:
    kind: Kind
    provider: Provider


FIELDS: dict[str, Field] = {
    "google_books_enabled": Field("bool", "google_books"),
    "google_books_api_key": Field("secret", "google_books"),
    "open_library_enabled": Field("bool", "open_library"),
    "metadata_contact": Field("text", "open_library"),
    "obalky_knih_enabled": Field("bool", "obalky_knih"),
}

# shown in the User-Agent of every catalogue request: an email address or a web address
_CONTACT = re.compile(r"[\w.@:/+~=?&%-]{3,200}")
_SECRET = re.compile(r"[\x21-\x7e]{8,500}")
# a book every catalogue knows, for the connection check
CHECK_ISBN = "9780141036144"


@dataclass
class Value:
    key: str
    kind: Kind
    provider: Provider
    value: bool | str | None
    """The value in force; for a secret always None."""
    source: Source
    is_set: bool = False
    hint: str | None = None
    """The last characters of a secret, so the administrator recognises it."""
    unreadable: bool = False
    """A stored secret that cannot be decrypted (restored without its key)."""


def _require_admin(ctx: Ctx) -> None:
    if not ctx.actor.is_instance_admin:
        raise Forbidden("only the instance administrator can do this")


def _stored(db: Session, box: SecretBox) -> dict[str, tuple[Any, bool]]:
    """Stored values by key: (value, unreadable)."""
    out: dict[str, tuple[Any, bool]] = {}
    for row in db.scalars(select(InstanceSetting).where(InstanceSetting.key.in_(FIELDS))):
        if row.secret:
            secret = box.open(row.key, row.value)
            out[row.key] = (secret, secret is None)
        else:
            try:
                out[row.key] = (json.loads(row.value), False)
            except ValueError:
                continue
    return out


def effective(settings: Settings, db: Session, box: SecretBox) -> Settings:
    """The settings in force: the environment first, then what was set in the UI."""
    update = {
        key: value
        for key, (value, unreadable) in _stored(db, box).items()
        if key not in settings.model_fields_set and not unreadable
    }
    return settings.model_copy(update=update) if update else settings


def describe(ctx: Ctx, settings: Settings, box: SecretBox) -> list[Value]:
    _require_admin(ctx)
    stored = _stored(ctx.db, box)
    out: list[Value] = []
    for key, f in FIELDS.items():
        source: Source
        if key in settings.model_fields_set:
            current, source = getattr(settings, key), "env"
            unreadable = False
        elif key in stored:
            (current, unreadable), source = stored[key], "ui"
        else:
            current, source, unreadable = getattr(settings, key), "default", False
        if f.kind == "secret":
            secret = current if isinstance(current, str) else None
            out.append(
                Value(
                    key,
                    f.kind,
                    f.provider,
                    None,
                    source,
                    is_set=bool(secret),
                    hint=f"…{secret[-4:]}" if secret and len(secret) >= 12 else None,
                    unreadable=unreadable,
                )
            )
        else:
            out.append(Value(key, f.kind, f.provider, current, source, is_set=current is not None))
    return out


def _clean(key: str, f: Field, value: Any) -> Any:
    if value is None:
        return None  # back to the default
    if f.kind == "bool":
        if not isinstance(value, bool):
            raise InvalidInput("expected true or false", field=key)
        return value
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise InvalidInput("expected text", field=key)
    value = value.strip()
    pattern = _SECRET if f.kind == "secret" else _CONTACT
    if not pattern.fullmatch(value):
        raise InvalidInput("invalid value", field=key, code=f"invalid_{f.kind}")
    return value


def update(ctx: Ctx, settings: Settings, box: SecretBox, changes: dict[str, Any]) -> list[Value]:
    """Set (or with None clear) settings; the environment's ones cannot be changed."""
    _require_admin(ctx)
    for key in changes:
        if key not in FIELDS:
            raise InvalidInput(f"unknown setting {key}", field=key)
        if key in settings.model_fields_set:
            raise Conflict("this setting is given on the server", field=key, code="set_on_server")
    for key, raw in changes.items():
        f = FIELDS[key]
        value = _clean(key, f, raw)
        row = ctx.db.get(InstanceSetting, key)
        if value is None:
            if row is not None:
                ctx.db.delete(row)
            continue
        text = box.seal(key, value) if f.kind == "secret" else json.dumps(value)
        if row is None:
            row = InstanceSetting(key=key, value=text, secret=f.kind == "secret")
            ctx.db.add(row)
        else:
            row.value, row.secret = text, f.kind == "secret"
        row.updated_by = ctx.actor.user_id
    ctx.db.flush()
    # which settings changed and by whom; never the values
    log.info(
        "integration settings changed",
        extra={"keys": sorted(changes), "user_id": str(ctx.actor.user_id)},
    )
    return describe(ctx, settings, box)


@dataclass
class Check:
    ok: bool
    found: bool
    error: str | None = None


def check(ctx: Ctx, provider: Provider, settings: Settings, http: SafeHttp) -> Check:
    """Ask a catalogue for a well-known book with the settings in force."""
    _require_admin(ctx)
    try:
        match provider:
            case "google_books":
                found = GoogleBooks(http, settings.google_books_api_key).by_isbn(CHECK_ISBN)
            case "open_library":
                found = OpenLibrary(http).by_isbn(CHECK_ISBN)
            case "obalky_knih":
                found = ObalkyKnih(http).records([CHECK_ISBN]).get(CHECK_ISBN)
    except ServiceError as e:
        status = e.details.get("status")
        return Check(ok=False, found=False, error=f"HTTP {status}" if status else str(e))
    return Check(ok=True, found=found is not None)
