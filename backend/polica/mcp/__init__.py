"""MCP endpoint for Claude (Streamable HTTP at ``/mcp``) with its OAuth server."""

import logging
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI
from mcp.server.auth.middleware.auth_context import AuthContextMiddleware
from mcp.server.auth.middleware.bearer_auth import BearerAuthBackend, RequireAuthMiddleware
from mcp.server.auth.provider import ProviderTokenVerifier
from mcp.server.auth.routes import (
    build_resource_metadata_url,
    create_auth_routes,
    create_protected_resource_routes,
)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.routing import Route

from polica.api.deps import AppState
from polica.mcp.provider import PolicaAuthProvider
from polica.mcp.server import build_server
from polica.services.oauth import SCOPE_READ, SCOPES, mcp_url

log = logging.getLogger(__name__)


def install(app: FastAPI, state: AppState) -> AbstractAsyncContextManager[None] | None:
    """Add the OAuth and MCP routes; returns the context that runs the MCP sessions."""
    settings = state.settings
    if not settings.mcp_enabled:
        return None
    # AuthSettings keeps a path-less URL without a trailing slash (exact issuer match).
    auth = AuthSettings.model_validate(
        {
            "issuer_url": settings.public_url,
            "resource_server_url": mcp_url(settings),
            "validate_token_resource": False,
        }
    )
    issuer = auth.issuer_url
    if issuer.scheme != "https" and issuer.host not in ("localhost", "127.0.0.1", "[::1]"):
        log.warning("MCP disabled: POLICA_PUBLIC_URL must use https")
        return None
    resource = auth.resource_server_url
    assert resource is not None
    provider = PolicaAuthProvider(state.database, settings)
    routes = create_auth_routes(
        provider,
        issuer_url=issuer,
        client_registration_options=ClientRegistrationOptions(
            enabled=True, default_scopes=list(SCOPES)
        ),
        revocation_options=RevocationOptions(enabled=True),
    )
    routes += create_protected_resource_routes(
        resource_url=resource,
        authorization_servers=[issuer],
        scopes_supported=list(SCOPES),
        resource_name="Polica",
    )

    server = build_server(state)
    parts = urlsplit(settings.public_url)
    server.streamable_http_app(
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[parts.netloc],
            allowed_origins=[f"{parts.scheme}://{parts.netloc}"],
        ),
    )
    sessions = server.session_manager
    endpoint = AuthenticationMiddleware(
        AuthContextMiddleware(
            RequireAuthMiddleware(
                StreamableHTTPASGIApp(sessions),
                [SCOPE_READ],
                build_resource_metadata_url(resource),
            )
        ),
        backend=BearerAuthBackend(ProviderTokenVerifier(provider)),
    )
    routes.append(Route("/mcp", endpoint=endpoint, methods=["GET", "POST", "DELETE"]))
    app.router.routes.extend(routes)

    @asynccontextmanager
    async def running() -> AsyncIterator[None]:
        async with sessions.run():
            yield

    state.mcp_active = True
    return running()
