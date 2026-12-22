"""OAuth 2.1 authorization for MCP clients (e.g. a claude.ai custom connector).

The user signs in to Polica, picks a library and confirms what the client may do.
Access is a *grant* (client + user + library + scopes); tokens belong to a grant
and only their hashes are stored. Revoking a grant ends all its tokens at once.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from polica.config import Settings
from polica.db import utcnow
from polica.models import Library, McpGrant, McpToken, OAuthClient, OAuthCode, OAuthRequest
from polica.security.crypto import hash_token, new_token
from polica.services.context import Actor, Ctx, Role, role_at_least
from polica.services.errors import Forbidden, InvalidInput, NotFound

SCOPE_READ = "library:read"
SCOPE_PROPOSE = "library:propose"
SCOPES = (SCOPE_READ, SCOPE_PROPOSE)
REQUEST_MINUTES = 10
CODE_MINUTES = 5
MAX_CLIENTS = 1000
UNUSED_CLIENT_AGE = timedelta(days=1)
REUSE_GRACE = timedelta(minutes=1)


def mcp_url(settings: Settings) -> str:
    return f"{settings.public_url}/mcp"


def _scopes(raw: str | list[str] | None) -> list[str]:
    values = raw.split() if isinstance(raw, str) else list(raw or [])
    return [s for s in SCOPES if s in values]


# ---------------------------------------------------------------- clients


def check_redirect_uri(uri: str) -> None:
    """Codes go only to https addresses, or to an app on the user's own computer."""
    parts = urlsplit(uri)
    local = parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")
    if (parts.scheme != "https" and not local) or not parts.hostname:
        raise InvalidInput("redirect address must use https")
    if parts.username is not None or parts.password is not None or parts.fragment:
        raise InvalidInput("invalid redirect address")


def _forget_unused_clients(db: Session) -> None:
    """Anyone may register a client, so those nobody connected do not pile up."""
    unused = ~select(McpGrant.id).where(McpGrant.client_id == OAuthClient.client_id).exists()
    db.execute(
        delete(OAuthClient).where(unused, OAuthClient.created_at < utcnow() - UNUSED_CLIENT_AGE)
    )
    over = (db.scalar(select(func.count()).select_from(OAuthClient)) or 0) - MAX_CLIENTS + 1
    if over > 0:
        oldest = select(OAuthClient.id).where(unused).order_by(OAuthClient.created_at).limit(over)
        db.execute(delete(OAuthClient).where(OAuthClient.id.in_(oldest)))


def register_client(db: Session, info: dict[str, Any]) -> None:
    for uri in info.get("redirect_uris") or []:
        check_redirect_uri(str(uri))
    _forget_unused_clients(db)
    # Clients may register their own scope names; ours are always allowed too, so that
    # the authorization request can ask for them.
    asked = str(info.get("scope") or "").split()
    info = {**info, "scope": " ".join(dict.fromkeys([*asked, *SCOPES]))}
    db.add(
        OAuthClient(
            client_id=str(info["client_id"]),
            info=info,
            client_name=(str(info.get("client_name") or "") or None),
        )
    )


def get_client(db: Session, client_id: str) -> dict[str, Any] | None:
    row = db.scalar(select(OAuthClient).where(OAuthClient.client_id == client_id))
    return row.info if row else None


# ---------------------------------------------------------------- consent


def create_request(db: Session, client_id: str, params: dict[str, Any]) -> str:
    """Remember an authorization request until the user decides; returns its key."""
    db.execute(delete(OAuthRequest).where(OAuthRequest.expires_at < utcnow()))
    key = new_token()
    db.add(
        OAuthRequest(
            key_hash=hash_token(key),
            client_id=client_id,
            params=params,
            expires_at=utcnow() + timedelta(minutes=REQUEST_MINUTES),
        )
    )
    return key


@dataclass
class PendingRequest:
    client_name: str | None
    redirect_host: str
    scopes: list[str]


def _request(db: Session, key: str) -> OAuthRequest:
    row = db.scalar(select(OAuthRequest).where(OAuthRequest.key_hash == hash_token(key)))
    if row is None or row.expires_at < utcnow():
        raise NotFound("authorization request not found or expired")
    return row


def pending_request(ctx: Ctx, key: str) -> PendingRequest:
    if ctx.actor.user_id is None:
        raise Forbidden("login required")
    row = _request(ctx.db, key)
    client = get_client(ctx.db, row.client_id) or {}
    return PendingRequest(
        client_name=client.get("client_name"),
        redirect_host=urlsplit(str(row.params["redirect_uri"])).hostname or "",
        scopes=_scopes(row.params.get("scopes")) or list(SCOPES),
    )


def _redirect(params: dict[str, Any], query: dict[str, str]) -> str:
    if params.get("state") is not None:
        query["state"] = str(params["state"])
    uri = str(params["redirect_uri"])
    return f"{uri}{'&' if '?' in uri else '?'}{urlencode(query)}"


def decide(
    ctx: Ctx,
    key: str,
    *,
    approve: bool,
    library_id: uuid.UUID | None = None,
    scopes: list[str] | None = None,
) -> str:
    """The user's answer; returns where the browser goes next (back to the client)."""
    if ctx.actor.user_id is None:
        raise Forbidden("login required")
    row = _request(ctx.db, key)
    params = row.params
    ctx.db.delete(row)
    if not approve:
        return _redirect(params, {"error": "access_denied"})
    if library_id is None:
        raise InvalidInput("choose a library", field="library_id")
    role = ctx.require(library_id, Role.viewer)
    granted = [s for s in _scopes(scopes) or list(SCOPES) if s in SCOPES]
    if SCOPE_READ not in granted:
        granted.insert(0, SCOPE_READ)
    if SCOPE_PROPOSE in granted and not role_at_least(role, Role.editor):
        granted.remove(SCOPE_PROPOSE)
    client = get_client(ctx.db, row.client_id) or {}
    grant = McpGrant(
        library_id=library_id,
        user_id=ctx.actor.user_id,
        client_id=row.client_id,
        client_name=client.get("client_name"),
        scopes=" ".join(granted),
    )
    ctx.db.add(grant)
    ctx.db.flush()
    code = new_token()
    ctx.db.add(
        OAuthCode(
            code_hash=hash_token(code),
            grant_id=grant.id,
            client_id=row.client_id,
            code_challenge=str(params["code_challenge"]),
            redirect_uri=str(params["redirect_uri"]),
            redirect_uri_explicit=bool(params.get("redirect_uri_provided_explicitly", True)),
            scopes=grant.scopes,
            resource=params.get("resource"),
            expires_at=utcnow() + timedelta(minutes=CODE_MINUTES),
        )
    )
    return _redirect(params, {"code": code})


# ---------------------------------------------------------------- tokens


def load_code(db: Session, client_id: str, code: str) -> OAuthCode | None:
    row = db.scalar(select(OAuthCode).where(OAuthCode.code_hash == hash_token(code)))
    if row is None or row.client_id != client_id or row.used or row.expires_at < utcnow():
        return None
    return row


@dataclass
class Issued:
    access_token: str
    refresh_token: str
    expires_in: int
    scopes: list[str]


def _issue(db: Session, settings: Settings, grant: McpGrant) -> Issued:
    access, refresh = new_token(), new_token()
    now = utcnow()
    minutes = settings.mcp_access_token_minutes
    db.add_all(
        [
            McpToken(
                grant_id=grant.id,
                kind="access",
                token_hash=hash_token(access),
                scopes=grant.scopes,
                expires_at=now + timedelta(minutes=minutes),
            ),
            McpToken(
                grant_id=grant.id,
                kind="refresh",
                token_hash=hash_token(refresh),
                scopes=grant.scopes,
                expires_at=now + timedelta(days=settings.mcp_refresh_token_days),
            ),
        ]
    )
    return Issued(access, refresh, minutes * 60, grant.scopes.split())


def _live_grant(db: Session, grant_id: uuid.UUID) -> McpGrant | None:
    grant = db.get(McpGrant, grant_id)
    if grant is None or grant.revoked_at is not None:
        return None
    return grant


def exchange_code(db: Session, settings: Settings, code: OAuthCode) -> Issued:
    code.used = True
    grant = _live_grant(db, code.grant_id)
    if grant is None:
        raise InvalidInput("grant revoked")
    return _issue(db, settings, grant)


def _token(db: Session, raw: str, kind: str) -> McpToken | None:
    row = db.scalar(select(McpToken).where(McpToken.token_hash == hash_token(raw)))
    if row is None or row.kind != kind or row.revoked_at is not None or row.expires_at < utcnow():
        return None
    if _live_grant(db, row.grant_id) is None:
        return None
    return row


def load_refresh(db: Session, client_id: str, raw: str) -> McpToken | None:
    row = _token(db, raw, "refresh")
    if row is None:
        return None
    grant = db.get(McpGrant, row.grant_id)
    return row if grant is not None and grant.client_id == client_id else None


def refresh_reused(db: Session, raw: str) -> None:
    """A refresh token works once. Used again later, somebody else has a copy: end the
    connection. (A client repeating a request whose answer got lost is only refused.)"""
    row = db.scalar(select(McpToken).where(McpToken.token_hash == hash_token(raw)))
    if row is None or row.kind != "refresh" or row.revoked_at is None:
        return
    if row.revoked_at < utcnow() - REUSE_GRACE:
        _revoke_grant(db, row.grant_id)


def exchange_refresh(db: Session, settings: Settings, row: McpToken) -> Issued:
    """Rotate: the used refresh token stops working."""
    row.revoked_at = utcnow()
    grant = _live_grant(db, row.grant_id)
    if grant is None:
        raise InvalidInput("grant revoked")
    return _issue(db, settings, grant)


@dataclass
class Access:
    grant: McpGrant
    token: McpToken


def load_access(db: Session, raw: str) -> Access | None:
    row = _token(db, raw, "access")
    if row is None:
        return None
    grant = db.get(McpGrant, row.grant_id)
    assert grant is not None
    library = db.get(Library, grant.library_id)
    if library is None or library.deleted_at is not None:
        return None
    # A member who left the library loses access even with a valid token.
    actor = Actor(user_id=grant.user_id, source="mcp")
    if Ctx(db=db, actor=actor).role_in(grant.library_id) is None:
        return None
    if grant.last_used_at is None or grant.last_used_at < utcnow() - timedelta(minutes=5):
        grant.last_used_at = utcnow()
    return Access(grant, row)


def revoke_token(db: Session, raw: str) -> None:
    """Revoking any token of a grant ends the whole grant (as the spec recommends)."""
    row = db.scalar(select(McpToken).where(McpToken.token_hash == hash_token(raw)))
    if row is not None:
        _revoke_grant(db, row.grant_id)


def _revoke_grant(db: Session, grant_id: uuid.UUID) -> None:
    now = utcnow()
    db.execute(update(McpGrant).where(McpGrant.id == grant_id).values(revoked_at=now))
    db.execute(
        update(McpToken)
        .where(McpToken.grant_id == grant_id, McpToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def revoke_all(db: Session, user_id: uuid.UUID) -> None:
    for grant_id in db.scalars(
        select(McpGrant.id).where(McpGrant.user_id == user_id, McpGrant.revoked_at.is_(None))
    ).all():
        _revoke_grant(db, grant_id)


# ---------------------------------------------------------------- settings UI


@dataclass
class GrantRow:
    grant: McpGrant
    library_name: str


def my_grants(ctx: Ctx) -> list[GrantRow]:
    if ctx.actor.user_id is None:
        raise Forbidden("login required")
    rows = ctx.db.execute(
        select(McpGrant, Library.name)
        .join(Library, Library.id == McpGrant.library_id)
        .where(McpGrant.user_id == ctx.actor.user_id, McpGrant.revoked_at.is_(None))
        .order_by(McpGrant.created_at.desc())
    ).all()
    return [GrantRow(g, name) for g, name in rows]


def revoke_grant(ctx: Ctx, grant_id: uuid.UUID) -> None:
    grant = ctx.db.get(McpGrant, grant_id)
    if grant is None or grant.user_id != ctx.actor.user_id:
        raise NotFound("connection not found")
    _revoke_grant(ctx.db, grant.id)
