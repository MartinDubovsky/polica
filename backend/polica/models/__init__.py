"""All ORM models; importing this module registers them on ``Base.metadata``."""

from polica.models.auth import Invite, NotificationSent, User, UserSession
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
    ShelfPhoto,
    Wish,
    Work,
    WorkContributor,
    WorkSubject,
)
from polica.models.files import FileImport, FileSettings, ItemFile
from polica.models.history import HistoryEntry
from polica.models.instance import InstanceSetting
from polica.models.library import Library, Membership, Person
from polica.models.notes import Note
from polica.models.organize import ListEntry, SavedView, WorkList
from polica.models.proposals import (
    Change,
    ChangeSet,
    McpGrant,
    McpToken,
    OAuthClient,
    OAuthCode,
    OAuthRequest,
)
from polica.models.reading import CalendarFeed, Loan, Reading, ReadingParticipant

__all__ = [
    "Bookcase",
    "CalendarFeed",
    "Change",
    "ChangeSet",
    "Creator",
    "Edition",
    "EditionContributor",
    "EditionWork",
    "FileImport",
    "FileSettings",
    "HistoryEntry",
    "InstanceSetting",
    "Invite",
    "Item",
    "ItemFile",
    "Library",
    "ListEntry",
    "Loan",
    "McpGrant",
    "McpToken",
    "Media",
    "Membership",
    "Note",
    "NotificationSent",
    "OAuthClient",
    "OAuthCode",
    "OAuthRequest",
    "Person",
    "Reading",
    "ReadingParticipant",
    "Room",
    "SavedView",
    "Series",
    "Shelf",
    "ShelfPhoto",
    "User",
    "UserSession",
    "Wish",
    "Work",
    "WorkContributor",
    "WorkList",
    "WorkSubject",
]
