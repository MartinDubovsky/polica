"""Background jobs that run inside the app process: the daily email digest.

(The daily backup has its own loop in :mod:`polica.backups`.)
"""

import asyncio
import logging

from polica import backups, mailer
from polica.config import Settings
from polica.db import Database, utcnow
from polica.services import notifications
from polica.services.notifications import Kind

log = logging.getLogger(__name__)


def send_digests(settings: Settings, database: Database, kinds: list[Kind] | None = None) -> None:
    """Email what is new; never raises (a failure is logged and retried next time)."""
    if not mailer.configured(settings):
        return
    try:
        with database.session_factory() as db:
            notifications.send_digests(db, settings, kinds=kinds)
    except Exception:
        log.exception("notification emails failed")


def backup_failed(settings: Settings, database: Database) -> None:
    """Tell the administrators at once that the automatic backup failed."""
    send_digests(settings, database, ["backup_failed"])


async def digest_loop(settings: Settings, database: Database) -> None:
    """Every day at ``POLICA_NOTIFY_TIME``: email the digest."""
    while True:
        wait = (
            backups.next_at(settings, settings.notify_time, utcnow()) - utcnow()
        ).total_seconds()
        await asyncio.sleep(max(wait, 1))
        await asyncio.to_thread(send_digests, settings, database)
