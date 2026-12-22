"""The files job: watches the drop-in folder, processes imports, keeps folders in
the library directory up to date.

One thread of work at a time, inside the app process. An upload wakes it at once;
otherwise it runs every ``POLICA_DROPIN_SECONDS``.
"""

import asyncio
import json
import logging
import os
import re
import shutil
import threading
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from polica.config import Settings
from polica.db import Database, utcnow, uuid7
from polica.files.probe import AUDIO, SUFFIXES, FileProblem, probe
from polica.metadata.service import MetadataService
from polica.models import FileImport, InstanceSetting, Library, Membership, User
from polica.services import file_imports, files
from polica.services.context import Ctx, Role
from polica.services.errors import Forbidden, ServiceError

log = logging.getLogger(__name__)

DROPIN_KEY = "dropin_library_id"
MIN_AGE = 5  # seconds since the last write
MAX_DEPTH = 6
MAX_SKIPPED = 50
CLEAN_EVERY = 3600
_IGNORED = re.compile(
    r"^(\.|~|@eaDir|Thumbs\.db$|desktop\.ini$)|\.(part|partial|tmp|crdownload)$", re.I
)
_SYSTEM = re.compile(r"^(\._.*|\.DS_Store|@eaDir|Thumbs\.db|desktop\.ini)$", re.I)
_DISC = re.compile(r"^(cd|dis[ck]|disk|č[aá]s[tť]|part|teil|parte)[ _.-]*\d+$", re.I)
_COVERS = ("cover", "folder", "front", "obalka")
_IMAGES = (".jpg", ".jpeg", ".png", ".webp")


@dataclass
class Unit:
    """Files in the drop-in folder that are one book."""

    paths: list[Path]
    label: str = ""
    sidecar: Path | None = None  # metadata.opf
    cover: Path | None = None


@dataclass
class DropinStatus:
    available: bool = False
    writable: bool = False
    checked_at: datetime | None = None
    waiting: int = 0  # files still being copied
    skipped: list[str] = field(default_factory=list)  # not supported, left where they are


def dropin_library(db: Session) -> Library | None:
    """The library files from the drop-in folder go to: chosen by the instance
    administrator, else the oldest library an administrator owns."""
    row = db.get(InstanceSetting, DROPIN_KEY)
    if row is not None:
        try:
            chosen = db.get(Library, uuid.UUID(json.loads(row.value)))
        except ValueError, TypeError:
            chosen = None
        if chosen is not None and chosen.deleted_at is None:
            return chosen
    return db.scalar(
        select(Library)
        .join(Membership, Membership.library_id == Library.id)
        .join(User, User.id == Membership.user_id)
        .where(
            Library.deleted_at.is_(None),
            Membership.role == Role.owner.value,
            User.is_instance_admin.is_(True),
        )
        .order_by(Library.created_at)
        .limit(1)
    )


def set_dropin_library(ctx: Ctx, library_id: uuid.UUID) -> None:
    if not ctx.actor.is_instance_admin:
        raise Forbidden("only the instance administrator can do this")
    ctx.require(library_id, Role.editor)
    row = ctx.db.get(InstanceSetting, DROPIN_KEY)
    if row is None:
        row = InstanceSetting(key=DROPIN_KEY, value="", secret=False)
        ctx.db.add(row)
    row.value, row.updated_by = json.dumps(str(library_id)), ctx.actor.user_id
    ctx.db.flush()


# ---------------------------------------------------------------- what is in the folder


def _visible(folder: Path) -> list[Path]:
    return sorted(
        (p for p in folder.iterdir() if not _IGNORED.search(p.name) and not p.is_symlink()),
        key=lambda p: files.natural_key(p.name),
    )


def _album(path: Path) -> str | None:
    try:
        info = probe(path)
    except FileProblem, OSError:
        return None
    return info.title.casefold() if info.strong and info.title else None


def collect(folder: Path, *, root: bool, depth: int = 0) -> Iterator[Unit]:
    """Books in a folder. Audio files of one album are one audiobook, also when they are
    split into "CD 1", "CD 2" folders; every ebook file is a book of its own."""
    if depth > MAX_DEPTH:
        return
    entries = _visible(folder)
    dirs = [p for p in entries if p.is_dir()]
    found = [p for p in entries if p.is_file()]
    ebooks = [p for p in found if SUFFIXES.get(p.suffix.lower()) in ("epub", "pdf")]
    audio = [p for p in found if SUFFIXES.get(p.suffix.lower()) in AUDIO]
    if not root:
        for d in [d for d in dirs if _DISC.match(d.name)]:
            tracks = [
                p for p in _visible(d) if p.is_file() and SUFFIXES.get(p.suffix.lower()) in AUDIO
            ]
            if tracks and not any(p.is_dir() for p in _visible(d)):
                audio += tracks
                dirs.remove(d)
    opf = next((p for p in found if p.suffix.lower() == ".opf"), None)
    images = [p for p in found if p.suffix.lower() in _IMAGES]
    cover = next((p for p in images if p.stem.casefold() in _COVERS), None)
    if cover is None and not root and len(images) == 1:
        cover = images[0]

    groups: dict[str, list[Path]] = {}
    for path in audio:
        # loose files in the drop-in folder itself: only the tags tell what belongs together
        alone = path.name if root else ""
        groups.setdefault(_album(path) or alone, []).append(path)
    books = [Unit([p]) for p in ebooks]
    books += [
        Unit(g, label="" if root or len(groups) > 1 else folder.name) for g in groups.values()
    ]
    # metadata and a cover in the folder describe the book only when there is one
    stems = {u.paths[0].stem for u in books if len(u.paths) == 1 and u.paths[0] in ebooks}
    if not root and (len(books) == 1 or (len(stems) == 1 and not audio)):
        for u in books:
            u.sidecar, u.cover = opf, cover
    yield from books
    for d in dirs:
        yield from collect(d, root=False, depth=depth + 1)


def _unsupported(folder: Path) -> Iterator[Path]:
    known = {*SUFFIXES, *_IMAGES, ".opf"}
    for current, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if not _IGNORED.search(d)]
        for name in sorted(names):
            if not _IGNORED.search(name) and Path(name).suffix.lower() not in known:
                yield Path(current) / name


class FileWorker:
    def __init__(
        self, settings: Settings, database: Database, metadata: Callable[[], MetadataService]
    ) -> None:
        self.settings = settings
        self.database = database
        self.metadata = metadata
        self.status = DropinStatus()
        self._seen: dict[Path, tuple[int, int]] = {}
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._event: asyncio.Event | None = None
        self._cleaned: datetime | None = None
        self._first = True

    # --- running

    def wake(self) -> None:
        """Process new uploads now. Safe to call from any thread."""
        if self._loop is not None and self._event is not None:
            self._loop.call_soon_threadsafe(self._event.set)

    async def loop(self) -> None:
        self._loop, self._event = asyncio.get_running_loop(), asyncio.Event()
        while True:
            await asyncio.to_thread(self.tick)
            try:
                async with asyncio.timeout(self.settings.dropin_seconds):
                    await self._event.wait()
            except TimeoutError:
                pass
            self._event.clear()

    def tick(self) -> None:
        """One round; never raises."""
        if not self._lock.acquire(blocking=False):
            return
        try:
            if self._first:
                self._first = False
                file_imports.recover(self.settings, self.database)
                self._refresh(everything=True)
            if self.settings.dropin_enabled:
                self._scan()
            self._process()
            self._refresh()
            now = utcnow()
            if self._cleaned is None or (now - self._cleaned).total_seconds() > CLEAN_EVERY:
                self._cleaned = now
                file_imports.clean_up(self.settings, self.database)
        except Exception:
            log.exception("the files job failed")
        finally:
            self._lock.release()

    def _process(self) -> None:
        metadata = self.metadata()
        for import_id in file_imports.pending(self.database):
            status = file_imports.process(
                self.settings,
                self.database,
                import_id,
                metadata.by_isbn,
                metadata.http.get_image,
            )
            log.info("file processed", extra={"file_import": str(import_id), "status": status})

    def _refresh(self, *, everything: bool = False) -> None:
        changed = files.take_changed(self.database.engine)
        if everything:
            with self.database.session_factory() as db:
                changed |= files.works_with_files(db)
        for work_id in changed:
            try:
                with self.database.session_factory() as db:
                    files.refresh_work(db, self.settings, work_id)
            except OSError, ServiceError:
                log.exception("the folder of a book could not be updated")

    # --- drop-in folder

    def _scan(self) -> None:
        root = self.settings.dropin_dir
        now = utcnow()
        if not root.is_dir():
            self.status = DropinStatus(checked_at=now)
            return
        if not os.access(root, os.W_OK):
            # files could be copied but not removed: they would come back every time
            self.status = DropinStatus(available=True, checked_at=now)
            return
        before, self._seen = self._seen, {}
        restless: set[Path] = set()  # entries of the root where something still changes
        for path in root.rglob("*"):
            if path.is_symlink() or not path.is_file() or path.name.startswith("."):
                continue
            stat = path.stat()
            mark = (stat.st_size, stat.st_mtime_ns)
            self._seen[path] = mark
            age = now.timestamp() - stat.st_mtime
            if before.get(path) != mark or 0 <= age < MIN_AGE or stat.st_size == 0:
                restless.add(root / path.relative_to(root).parts[0])
        waiting = 0
        with self.database.session_factory() as db:
            library = dropin_library(db)
            library_id = library.id if library else None
        if library_id is not None:
            for unit in list(collect(root, root=True)):
                top = {root / p.relative_to(root).parts[0] for p in unit.paths}
                if top & restless:
                    waiting += len(unit.paths)
                    continue
                try:
                    self._take(library_id, unit)
                except OSError, ServiceError:
                    log.exception("a file from the drop-in folder could not be taken")
        skipped = [str(p.relative_to(root)) for p in _unsupported(root)]
        self.status = DropinStatus(True, True, now, waiting, skipped[:MAX_SKIPPED])

    def _take(self, library_id: uuid.UUID, unit: Unit) -> None:
        """Move one book from the drop-in folder to the waiting room."""
        settings = self.settings
        size = sum(p.stat().st_size for p in unit.paths)
        file_imports.check_space(settings, size)
        entries: list[dict[str, Any]] = [
            {
                "name": p.name[:300],
                "stored": f"{i}{p.suffix.lower()}",
                "size": p.stat().st_size,
            }
            for i, p in enumerate(unit.paths)
        ]
        found: dict[str, Any] = {}
        row = FileImport(
            id=uuid7(),
            library_id=library_id,
            source="dropin",
            status="uploading",
            label=(unit.label or unit.paths[0].name)[:300],
            files=entries,
            found=found,
        )
        folder = file_imports.staging_dir(settings, row.id)
        folder.mkdir(parents=True)
        if unit.sidecar and unit.sidecar.is_file():
            shutil.copyfile(unit.sidecar, folder / "sidecar.opf")
            found["sidecar"] = "sidecar.opf"
        if unit.cover and unit.cover.is_file():
            name = f"sidecar{unit.cover.suffix.lower()}"
            shutil.copyfile(unit.cover, folder / name)
            found["sidecar_cover"] = name
        with self.database.session_factory() as db:
            db.add(row)
            db.commit()
            for path, entry in zip(unit.paths, entries, strict=True):
                _move(path, folder / entry["stored"])
            row.status = "pending"
            db.commit()
        self._tidy({p.parent for p in unit.paths}, [unit.sidecar, unit.cover])

    def _tidy(self, folders: set[Path], sidecars: list[Path | None]) -> None:
        """Remove folders that held only the books just taken."""
        root = self.settings.dropin_dir
        for start in folders:
            folder = start
            while folder != root and folder.is_relative_to(root):
                left = {p for p in folder.iterdir() if not _SYSTEM.match(p.name)}
                if left - {s for s in sidecars if s}:
                    break
                shutil.rmtree(folder)  # only our sidecars and system files are left
                folder = folder.parent


def _move(source: Path, target: Path) -> None:
    """Across file systems: the original goes only when the copy is complete."""
    try:
        source.rename(target)
    except OSError:
        part = target.with_name(target.name + ".part")
        shutil.copyfile(source, part)
        if part.stat().st_size != source.stat().st_size:
            raise OSError("incomplete copy") from None
        part.replace(target)
        source.unlink()
