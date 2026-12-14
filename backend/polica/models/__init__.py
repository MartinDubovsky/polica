"""All ORM models; importing this module registers them on ``Base.metadata``."""

from polica.models.auth import Invite, User, UserSession
from polica.models.catalog import (
    Bookcase,
    Creator,
    Edition,
    EditionContributor,
    EditionWork,
    Item,
    Media,
    Room,
    Series,
    Shelf,
    Wish,
    Work,
    WorkContributor,
    WorkSubject,
)
from polica.models.history import HistoryEntry
from polica.models.library import Library, Membership, Person
from polica.models.organize import ListEntry, SavedView, WorkList

__all__ = [
    "Bookcase",
    "Creator",
    "Edition",
    "EditionContributor",
    "EditionWork",
    "HistoryEntry",
    "Invite",
    "Item",
    "Library",
    "ListEntry",
    "Media",
    "Membership",
    "Person",
    "Room",
    "SavedView",
    "Series",
    "Shelf",
    "User",
    "UserSession",
    "Wish",
    "Work",
    "WorkContributor",
    "WorkList",
    "WorkSubject",
]
