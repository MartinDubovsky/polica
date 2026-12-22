"""OAuth authorization server for MCP clients, backed by the database.

Implements the MCP SDK's provider protocol; the SDK handles the HTTP side
(metadata, PKCE, redirect URI and client checks). Database work runs in a thread.
"""

from collections.abc import Callable
from typing import Any, TypeVar
from urllib.parse import urlencode

import anyio
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl
from sqlalchemy.orm import Session

from polica.config import Settings
from polica.db import Database
from polica.services import oauth
from polica.services.errors import ServiceError

T = TypeVar("T")


def _same_resource(a: str, b: str) -> bool:
    return a.rstrip("/") == b.rstrip("/")


class PolicaAuthProvider:
    def __init__(self, database: Database, settings: Settings) -> None:
        self.database = database
        self.settings = settings
        self.resource = oauth.mcp_url(settings)

    async def _db(self, fn: Callable[[Session], T]) -> T:
        def work() -> T:
            with self.database.session_factory() as db:
                try:
                    result = fn(db)
                    db.commit()
                    return result
                except BaseException:
                    db.rollback()
                    raise

        return await anyio.to_thread.run_sync(work)

    # ------------------------------------------------------------ clients

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        info = await self._db(lambda db: oauth.get_client(db, client_id))
        return OAuthClientInformationFull.model_validate(info) if info else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        data = client_info.model_dump(mode="json", exclude_none=True)
        try:
            await self._db(lambda db: oauth.register_client(db, data))
        except ServiceError as exc:
            raise RegistrationError("invalid_client_metadata", str(exc)) from exc

    # ------------------------------------------------------------ authorization

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        if params.resource and not _same_resource(params.resource, self.resource):
            raise AuthorizeError("invalid_target", "unknown resource")
        stored = {
            "state": params.state,
            "scopes": params.scopes or [],
            "code_challenge": params.code_challenge,
            "redirect_uri": str(params.redirect_uri),
            "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly,
            "resource": params.resource,
        }
        key = await self._db(lambda db: oauth.create_request(db, str(client.client_id), stored))
        return f"{self.settings.public_url}/oauth/consent?{urlencode({'request': key})}"

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        def load(db: Session) -> AuthorizationCode | None:
            row = oauth.load_code(db, str(client.client_id), authorization_code)
            if row is None:
                return None
            return AuthorizationCode(
                code=authorization_code,
                scopes=row.scopes.split(),
                expires_at=row.expires_at.timestamp(),
                client_id=row.client_id,
                code_challenge=row.code_challenge,
                redirect_uri=AnyUrl(row.redirect_uri),
                redirect_uri_provided_explicitly=row.redirect_uri_explicit,
                resource=row.resource,
                subject=str(row.grant_id),
            )

        return await self._db(load)

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        def exchange(db: Session) -> OAuthToken:
            row = oauth.load_code(db, str(client.client_id), authorization_code.code)
            if row is None:
                raise TokenError("invalid_grant", "authorization code is no longer valid")
            try:
                issued = oauth.exchange_code(db, self.settings, row)
            except ServiceError as exc:
                raise TokenError("invalid_grant", str(exc)) from exc
            return _token(issued)

        return await self._db(exchange)

    # ------------------------------------------------------------ refresh

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        def load(db: Session) -> RefreshToken | None:
            row = oauth.load_refresh(db, str(client.client_id), refresh_token)
            if row is None:
                oauth.refresh_reused(db, refresh_token)
                return None
            return RefreshToken(
                token=refresh_token,
                client_id=str(client.client_id),
                scopes=row.scopes.split(),
                expires_at=int(row.expires_at.timestamp()),
                subject=str(row.grant_id),
            )

        return await self._db(load)

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        def exchange(db: Session) -> OAuthToken:
            row = oauth.load_refresh(db, str(client.client_id), refresh_token.token)
            if row is None:
                raise TokenError("invalid_grant", "refresh token is no longer valid")
            try:
                return _token(oauth.exchange_refresh(db, self.settings, row))
            except ServiceError as exc:
                raise TokenError("invalid_grant", str(exc)) from exc

        return await self._db(exchange)

    # ------------------------------------------------------------ access

    async def load_access_token(self, token: str) -> AccessToken | None:
        def load(db: Session) -> AccessToken | None:
            access = oauth.load_access(db, token)
            if access is None:
                return None
            return AccessToken(
                token=token,
                client_id=access.grant.client_id,
                scopes=access.token.scopes.split(),
                expires_at=int(access.token.expires_at.timestamp()),
                resource=self.resource,
                subject=str(access.grant.user_id),
                claims={
                    "grant_id": str(access.grant.id),
                    "library_id": str(access.grant.library_id),
                    "client_name": access.grant.client_name,
                },
            )

        return await self._db(load)

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        await self._db(lambda db: oauth.revoke_token(db, token.token))

    async def exchange_identity_assertion(self, *args: Any, **kwargs: Any) -> OAuthToken:
        raise TokenError("unsupported_grant_type", "not supported")


def _token(issued: oauth.Issued) -> OAuthToken:
    return OAuthToken(
        access_token=issued.access_token,
        token_type="Bearer",  # noqa: S106
        expires_in=issued.expires_in,
        scope=" ".join(issued.scopes),
        refresh_token=issued.refresh_token,
    )
