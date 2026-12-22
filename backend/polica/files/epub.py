"""EPUB: metadata from the package document, the cover, an ISBN from the text."""

import posixpath
import re
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from polica.files.probe import (
    MAX_COVER,
    FileProblem,
    Probe,
    clean,
    clean_text,
    isbn_in_text,
    isbn_of,
    language,
    names,
    year,
)

MAX_ENTRIES = 20_000
MAX_TOTAL = 2 * 1024**3  # unpacked
MAX_RATIO = 300
MAX_XML = 5 * 1024**2
MAX_PAGE = 2 * 1024**2  # one document looked at for an ISBN

# Mangled fonts are fine: that is not copy protection.
FONT_ALGORITHMS = {
    "http://www.idpf.org/2008/embedding",
    "http://ns.adobe.com/pdf/enc#RC",
}


def is_epub(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            return "META-INF/container.xml" in zf.NameToInfo
    except zipfile.BadZipFile, OSError, ValueError, NotImplementedError:
        return False


def _check(zf: zipfile.ZipFile) -> None:
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_TOTAL:
        raise FileProblem("suspicious_archive")
    for i in infos:
        if i.file_size > 10 * 1024**2 and i.file_size > MAX_RATIO * max(i.compress_size, 1):
            raise FileProblem("suspicious_archive")


def _read(zf: zipfile.ZipFile, name: str, limit: int) -> bytes | None:
    """One entry, never more than ``limit`` bytes; None when missing or too large."""
    info = zf.NameToInfo.get(name)
    if info is None or info.flag_bits & 0x1:
        return None
    with zf.open(info) as f:
        data = f.read(limit + 1)
    return data if len(data) <= limit else None


def _xml(data: bytes | None) -> ET.Element | None:
    if data is None or b"<!ENTITY" in data:
        return None
    try:
        return ET.fromstring(data)  # noqa: S314 (entities refused, size limited)
    except ET.ParseError, ValueError, LookupError:
        return None


def _local(el: ET.Element) -> str:
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def _attr(el: ET.Element, name: str) -> str | None:
    for key, value in el.attrib.items():
        if key.rsplit("}", 1)[-1] == name:
            return value
    return None


def _protected(zf: zipfile.ZipFile) -> bool:
    lower = {n.lower() for n in zf.NameToInfo}
    if "meta-inf/rights.xml" in lower or "meta-inf/license.lcpl" in lower:
        return True
    root = _xml(_read(zf, "META-INF/encryption.xml", MAX_XML))
    if root is None:
        return False
    return any(
        _local(el) == "EncryptionMethod" and _attr(el, "Algorithm") not in FONT_ALGORITHMS
        for parent in root.iter()
        if _local(parent) == "EncryptedData"
        for el in parent
    )


def parse_opf(root: ET.Element) -> tuple[Probe, dict[str, Any]]:
    """Metadata of a package document (also of a Calibre ``metadata.opf``)."""
    p = Probe(format="epub")
    metadata = next((e for e in root if _local(e) == "metadata"), None)
    extra: dict[str, Any] = {"cover_id": None}
    if metadata is None:
        return p, extra
    nodes = list(metadata.iter())
    refines: dict[str, dict[str, str]] = {}
    plain: dict[str, str] = {}
    collections: list[tuple[str | None, str]] = []
    for el in nodes:
        if _local(el) != "meta":
            continue
        prop, target, text = el.get("property"), el.get("refines"), clean(el.text)
        if prop and target and text:
            refines.setdefault(target.lstrip("#"), {})[prop] = text
        elif prop and text:
            plain.setdefault(prop, text)
            if prop == "belongs-to-collection":
                collections.append((el.get("id"), text))
        elif el.get("name") and el.get("content"):
            plain.setdefault(str(el.get("name")), str(el.get("content")))

    titles: list[tuple[str, str]] = []
    people: dict[str, list[str]] = {"aut": [], "trl": [], "nrt": []}
    for el in nodes:
        name, text = _local(el), clean(el.text)
        if not text:
            continue
        more = refines.get(el.get("id") or "", {})
        match name:
            case "title":
                titles.append((more.get("title-type", ""), text))
            case "creator" | "contributor":
                role = _attr(el, "role") or more.get("role") or ("aut" if name == "creator" else "")
                if role in people:
                    people[role] += names(text)
            case "publisher":
                p.publisher = p.publisher or clean(text, 300)
            case "language":
                p.language = p.language or language(text)
            case "date":
                event = _attr(el, "event")
                if event in (None, "publication", "original-publication"):
                    p.year = p.year or year(text)
            case "description":
                p.description = p.description or clean_text("".join(el.itertext()))
            case "subject":
                p.subjects += [s for part in text.split(";") if (s := clean(part, 200))]
            case "identifier":
                p.isbn = p.isbn or isbn_of(text)
    main = next((t for kind, t in titles if kind == "main"), titles[0][1] if titles else None)
    p.title = main
    p.subtitle = next((t for kind, t in titles if kind == "subtitle"), None)
    unique = {k: list(dict.fromkeys(v)) for k, v in people.items()}
    p.authors, p.translators, p.narrators = unique["aut"], unique["trl"], unique["nrt"]
    p.subjects = list(dict.fromkeys(p.subjects))[:30]
    p.series = clean(plain.get("calibre:series"), 300)
    position = plain.get("calibre:series_index")
    if not p.series and collections:
        ref, p.series = collections[0][0], clean(collections[0][1], 300)
        position = refines.get(ref or "", {}).get("group-position")
    if p.series and position:
        try:
            value = float(position)
            p.series_position = value if 0 <= value <= 100_000 else None
        except ValueError:
            pass
    p.strong = bool(p.title and p.authors and p.title.lower() not in ("unknown", "untitled"))
    extra["cover_id"] = plain.get("cover")
    return p, extra


def read_opf(path: Path) -> Probe | None:
    """A ``metadata.opf`` lying next to a book (Calibre)."""
    if path.stat().st_size > MAX_XML:
        return None
    root = _xml(path.read_bytes())
    return parse_opf(root)[0] if root is not None else None


def read(path: Path) -> Probe:
    try:
        with zipfile.ZipFile(path) as zf:
            _check(zf)
            if _protected(zf):
                raise FileProblem("drm")
            return _read_book(zf)
    except (zipfile.BadZipFile, OSError, EOFError, NotImplementedError, RuntimeError) as e:
        raise FileProblem("damaged") from e
    except zipfile.zlib.error as e:  # type: ignore[attr-defined]
        raise FileProblem("damaged") from e


def _read_book(zf: zipfile.ZipFile) -> Probe:
    container = _xml(_read(zf, "META-INF/container.xml", MAX_XML))
    opf_name = next(
        (
            el.get("full-path")
            for el in (container.iter() if container is not None else ())
            if _local(el) == "rootfile" and el.get("full-path")
        ),
        None,
    )
    root = _xml(_read(zf, unquote(opf_name or ""), MAX_XML))
    if root is None or opf_name is None:
        raise FileProblem("damaged")
    p, extra = parse_opf(root)
    base = posixpath.dirname(unquote(opf_name))
    manifest: dict[str, tuple[str, str, str]] = {}
    spine: list[str] = []
    guide_cover: str | None = None
    for el in root.iter():
        match _local(el):
            case "item":
                href = posixpath.normpath(posixpath.join(base, unquote(el.get("href") or "")))
                manifest[el.get("id") or ""] = (
                    href,
                    el.get("media-type") or "",
                    el.get("properties") or "",
                )
            case "itemref":
                spine.append(el.get("idref") or "")
            case "reference" if (el.get("type") or "").lower() == "cover":
                guide_cover = posixpath.normpath(
                    posixpath.join(base, unquote((el.get("href") or "").split("#")[0]))
                )
    p.cover = _cover(zf, manifest, extra["cover_id"], guide_cover)
    if p.isbn is None:
        # the imprint is at the beginning or at the very end
        docs = [manifest[i][0] for i in spine if i in manifest]
        for name in dict.fromkeys([*docs[:8], *docs[-3:]]):
            data = _read(zf, name, MAX_PAGE)
            if data and (found := isbn_in_text(_plain(data))):
                p.text_isbn = found
                break
    return p


def _plain(data: bytes) -> str:
    text = data.decode("utf-8", "replace")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]{0,2000}>", " ", text).replace("&nbsp;", " "))


def _cover(
    zf: zipfile.ZipFile,
    manifest: dict[str, tuple[str, str, str]],
    cover_id: str | None,
    guide_cover: str | None,
) -> bytes | None:
    names_: list[str] = [h for h, _, props in manifest.values() if "cover-image" in props.split()]
    if cover_id in manifest and manifest[cover_id][1].startswith("image/"):
        names_.append(manifest[cover_id][0])
    page = guide_cover
    if page and (root := _xml(_read(zf, page, MAX_XML))) is not None:
        for el in root.iter():
            src = _attr(el, "src") if _local(el) == "img" else _attr(el, "href")
            if _local(el) in ("img", "image") and src:
                names_.append(
                    posixpath.normpath(posixpath.join(posixpath.dirname(page), unquote(src)))
                )
                break
    names_ += [
        h
        for h, mime, _ in manifest.values()
        if mime.startswith("image/") and "cover" in posixpath.basename(h).lower()
    ]
    for name in dict.fromkeys(names_):
        data = _read(zf, name, MAX_COVER)
        if data:
            return data
    return None
