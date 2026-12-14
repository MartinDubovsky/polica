"""The signed-in user's notifications across all their libraries."""

import uuid
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from polica import mailer
from polica.api.deps import DB, RequiredAuth, State
from polica.services import notifications as svc

router = APIRouter(tags=["notifications"])


class NotificationOut(BaseModel):
    key: str
    kind: Literal["loan_due", "loan_overdue", "proposals", "backup_failed", "backup_unavailable"]
    path: str
    library_id: uuid.UUID | None
    library_name: str | None
    title: str | None
    person: str | None
    direction: str | None
    due_on: date | None
    count: int
    at: datetime | None
    detail: str | None


class NotificationsOut(BaseModel):
    items: list[NotificationOut]
    email: bool
    """True when the server can send email (SMTP is configured)."""


@router.get("/notifications", response_model=NotificationsOut)
def notifications(auth: RequiredAuth, db: DB, state: State) -> NotificationsOut:
    items = svc.for_user(db, state.settings, auth.user)
    return NotificationsOut(
        items=[NotificationOut.model_validate(n, from_attributes=True) for n in items],
        email=mailer.configured(state.settings),
    )
