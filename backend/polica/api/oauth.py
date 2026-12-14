"""Consent page data for MCP clients and the user's connections."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Path
from pydantic import BaseModel

from polica.api.deps import CtxDep, State
from polica.services import libraries, oauth

router = APIRouter(tags=["mcp"])

Key = Annotated[str, Path(min_length=20, max_length=100)]


class LibraryChoice(BaseModel):
    id: uuid.UUID
    name: str
    role: str


class ConsentRequest(BaseModel):
    client_name: str | None
    redirect_host: str
    scopes: list[str]
    libraries: list[LibraryChoice]


class ConsentAnswer(BaseModel):
    approve: bool
    library_id: uuid.UUID | None = None
    scopes: list[str] | None = None


class ConsentResult(BaseModel):
    redirect_url: str


class Connection(BaseModel):
    id: uuid.UUID
    client_name: str | None
    library_id: uuid.UUID
    library_name: str
    scopes: list[str]
    created_at: datetime
    last_used_at: datetime | None


class McpInfo(BaseModel):
    enabled: bool
    url: str


@router.get("/oauth/requests/{key}", response_model=ConsentRequest)
def consent_request(key: Key, ctx: CtxDep) -> Any:
    pending = oauth.pending_request(ctx, key)
    return ConsentRequest(
        client_name=pending.client_name,
        redirect_host=pending.redirect_host,
        scopes=pending.scopes,
        libraries=[
            LibraryChoice(id=lib.id, name=lib.name, role=role)
            for lib, role in libraries.list_my_libraries(ctx)
        ],
    )


@router.post("/oauth/requests/{key}", response_model=ConsentResult)
def consent_answer(key: Key, body: ConsentAnswer, ctx: CtxDep) -> Any:
    url = oauth.decide(
        ctx, key, approve=body.approve, library_id=body.library_id, scopes=body.scopes
    )
    return ConsentResult(redirect_url=url)


@router.get("/mcp/info", response_model=McpInfo)
def mcp_info(state: State, ctx: CtxDep) -> Any:
    s = state.settings
    return McpInfo(enabled=state.mcp_active, url=oauth.mcp_url(s))


@router.get("/mcp/connections", response_model=list[Connection])
def connections(ctx: CtxDep) -> Any:
    return [
        Connection(
            id=row.grant.id,
            client_name=row.grant.client_name,
            library_id=row.grant.library_id,
            library_name=row.library_name,
            scopes=row.grant.scopes.split(),
            created_at=row.grant.created_at,
            last_used_at=row.grant.last_used_at,
        )
        for row in oauth.my_grants(ctx)
    ]


@router.delete("/mcp/connections/{grant_id}", status_code=204)
def revoke_connection(grant_id: uuid.UUID, ctx: CtxDep) -> None:
    oauth.revoke_grant(ctx, grant_id)
