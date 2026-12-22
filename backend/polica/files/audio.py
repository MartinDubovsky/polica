"""MP3 (ID3v2) and MP4 audio (M4B/M4A): tags, cover, duration and chapters.

Written against the ID3v2.2-2.4 and ISO base media file formats. Only headers are
read, with limits everywhere: sizes in the file are never trusted.
"""

import re
import struct
from collections.abc import Iterator
from pathlib import Path
from typing import IO, Any

from polica.files.probe import (
    MAX_CHAPTERS,
    MAX_COVER,
    FileProblem,
    Probe,
    clean,
    clean_text,
    isbn_of,
    language,
    names,
    number,
    year,
)

MAX_ID3 = 64 * 1024**2
MAX_ATOM = 64 * 1024**2  # tables and tags kept in memory
MAX_DEPTH = 12


def _finish(
    p: Probe,
    tags: dict[str, str],
    *,
    album: str | None,
    title: str | None,
    artist: str | None,
    album_artist: str | None,
    composer: str | None,
) -> Probe:
    """Audiobook conventions: the album is the book, the album artist (or artist) the
    author, the composer (or a "narrator" tag) the narrator."""
    p.track_title = clean(title)
    p.title = clean(album) or p.track_title
    p.authors = names(album_artist or artist)
    narrator = tags.get("narrator") or tags.get("nrt") or composer
    if not narrator and album_artist and artist and artist != album_artist:
        narrator = artist
    p.narrators = [n for n in names(narrator) if n not in p.authors]
    p.isbn = isbn_of(tags.get("isbn"))
    p.series = clean(tags.get("series") or tags.get("mvnm"), 300)
    position = tags.get("series-part") or tags.get("mvin") or ""
    if p.series and (m := re.match(r"\d+(?:\.\d+)?", position.strip())):
        p.series_position = float(m.group())
    p.strong = bool(clean(album) and p.authors)
    return p


# ---------------------------------------------------------------- MP3


def _syncsafe(b: bytes) -> int:
    return (b[0] & 0x7F) << 21 | (b[1] & 0x7F) << 14 | (b[2] & 0x7F) << 7 | (b[3] & 0x7F)


_ENCODINGS = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}


def _decode(encoding: int, raw: bytes) -> str:
    name = _ENCODINGS.get(encoding, "latin-1")
    if name == "latin-1":
        try:  # many old taggers wrote the local code page; UTF-8 is recognisable
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("cp1250", "replace")
    return raw.decode(name, "replace")


def _split(encoding: int, raw: bytes) -> tuple[bytes, bytes]:
    """Text up to its terminator, and the rest."""
    if encoding in (1, 2):
        for i in range(0, len(raw) - 1, 2):
            if raw[i : i + 2] == b"\0\0":
                return raw[:i], raw[i + 2 :]
        return raw, b""
    head, _, rest = raw.partition(b"\0")
    return head, rest


# ID3v2.2 names → v2.3/2.4
_V22 = {
    "TT2": "TIT2", "TAL": "TALB", "TP1": "TPE1", "TP2": "TPE2", "TCM": "TCOM", "TRK": "TRCK",
    "TPA": "TPOS", "TYE": "TYER", "TLA": "TLAN", "TPB": "TPUB", "TCO": "TCON", "COM": "COMM",
    "TXX": "TXXX", "PIC": "PIC",
}  # fmt: skip


def _frames(data: bytes, version: int) -> Iterator[tuple[str, bytes]]:
    pos = 0
    head = 6 if version == 2 else 10
    while pos + head <= len(data) and data[pos] != 0:
        if version == 2:
            name = data[pos : pos + 3].decode("latin-1")
            size, flags = int.from_bytes(data[pos + 3 : pos + 6]), 0
        else:
            name = data[pos : pos + 4].decode("latin-1")
            raw = data[pos + 4 : pos + 8]
            size = _syncsafe(raw) if version == 4 else int.from_bytes(raw)
            flags = data[pos + 9]
        pos += head
        if size <= 0 or pos + size > len(data) or not re.fullmatch(r"[A-Z0-9]{3,4}", name):
            return
        body = data[pos : pos + size]
        pos += size
        if version == 4:
            if flags & 0x0C:  # compressed or encrypted frame
                continue
            if flags & 0x40:
                body = body[1:]
            if flags & 0x01:
                body = body[4:]
            if flags & 0x02:
                body = body.replace(b"\xff\x00", b"\xff")
        elif flags & 0xC0:
            continue
        yield _V22.get(name, name) if version == 2 else name, body


def _picture(name: str, body: bytes) -> bytes:
    encoding = body[0]
    rest = body[4:] if name == "PIC" else body[1:].partition(b"\0")[2]  # skip the image type
    return _split(encoding, rest[1:])[1]  # skip the picture type and its description


def read_mp3(path: Path) -> Probe:
    p = Probe(format="mp3")
    size = path.stat().st_size
    tags: dict[str, str] = {}
    text: dict[str, str] = {}
    chapters: list[tuple[float, str]] = []
    start = 0
    with path.open("rb") as f:
        header = f.read(10)
        if header[:3] == b"ID3" and len(header) == 10:
            version, length = header[3], _syncsafe(header[6:10])
            start = 10 + length + (10 if header[5] & 0x10 else 0)
            if version in (2, 3, 4) and length <= MAX_ID3:
                data = f.read(length)
                if header[5] & 0x80 and version < 4:
                    data = data.replace(b"\xff\x00", b"\xff")
                if header[5] & 0x40 and version > 2 and len(data) > 4:  # extended header
                    skip = _syncsafe(data) if version == 4 else int.from_bytes(data[:4]) + 4
                    data = data[skip:]
                for name, body in _frames(data, version):
                    if not body:
                        continue
                    if name in ("APIC", "PIC"):
                        if p.cover is None and len(body) <= MAX_COVER:
                            p.cover = _picture(name, body) or None
                    elif name == "TXXX":
                        key, value = _split(body[0], body[1:])
                        tags[_decode(body[0], key).strip().lower()] = _decode(body[0], value).strip(
                            "\0 "
                        )
                    elif name == "COMM" and len(body) > 4:
                        text.setdefault("COMM", _decode(body[0], _split(body[0], body[4:])[1]))
                    elif name == "CHAP" and len(chapters) < MAX_CHAPTERS:
                        rest = body.partition(b"\0")[2]
                        if len(rest) >= 16:
                            label = ""
                            for sub, value in _frames(rest[16:], version):
                                if sub == "TIT2" and value:
                                    label = _decode(value[0], value[1:])
                            chapters.append((int.from_bytes(rest[:4]) / 1000, label))
                    elif name[0] == "T":
                        text.setdefault(name, _decode(body[0], body[1:]).strip("\0 "))
        p.duration = _mp3_duration(f, start, size)
    tags.setdefault("mvnm", text.get("MVNM", ""))
    tags.setdefault("mvin", text.get("MVIN", ""))
    p.year = year(text.get("TDOR") or text.get("TORY") or text.get("TDRC") or text.get("TYER"))
    p.language = language(text.get("TLAN"))
    p.publisher = clean(text.get("TPUB"), 300)
    p.description = clean_text(tags.get("description") or text.get("TDES") or text.get("COMM"))
    p.track = number(text.get("TRCK"))
    p.disc = number(text.get("TPOS"))
    p.chapters = tidy_chapters(chapters, p.duration)
    return _finish(
        p,
        tags,
        album=text.get("TALB"),
        title=text.get("TIT2"),
        artist=text.get("TPE1"),
        album_artist=text.get("TPE2"),
        composer=text.get("TCOM"),
    )


_BITRATES = {  # (mpeg 1?, layer) → kbit/s
    (True, 3): (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0),
    (True, 2): (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 0),
    (False, 3): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0),
    (False, 2): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0),
}
_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _mp3_header(b: bytes) -> tuple[int, int, int, bool] | None:
    """(bitrate, sample rate, samples per frame, mpeg 1?) of a frame header."""
    if len(b) < 4 or b[0] != 0xFF or b[1] & 0xE0 != 0xE0:
        return None
    version, layer = (b[1] >> 3) & 3, 4 - ((b[1] >> 1) & 3)
    rate_index = (b[2] >> 2) & 3
    if version == 1 or layer not in (2, 3) or rate_index == 3:
        return None
    first = version == 3
    kbps = _BITRATES[(first, layer)][b[2] >> 4]
    if not kbps:
        return None
    samples = 1152 if first or layer == 2 else 576
    return kbps * 1000, _RATES[version][rate_index], samples, first


def _mp3_duration(f: IO[bytes], start: int, size: int) -> float | None:
    f.seek(start)
    data = f.read(256 * 1024)
    for i in range(len(data) - 4):
        if data[i] != 0xFF:
            continue
        head = _mp3_header(data[i : i + 4])
        if head is None:
            continue
        bitrate, rate, samples, first = head
        # two headers in a row: a real frame, not a random 0xFF
        length = samples // 8 * bitrate // rate + ((data[i + 2] >> 1) & 1)
        following = data[i + length : i + length + 4]
        if len(following) == 4 and _mp3_header(following) is None:
            continue
        mono = data[i + 3] >> 6 == 3
        side = i + 4 + ((17 if mono else 32) if first else (9 if mono else 17))
        frames = 0
        if data[side : side + 4] in (b"Xing", b"Info") and data[side + 7] & 1:
            frames = int.from_bytes(data[side + 8 : side + 12])
        elif data[i + 36 : i + 40] == b"VBRI":
            frames = int.from_bytes(data[i + 50 : i + 54])
        if frames:
            return round(frames * samples / rate, 3)
        return round((size - start - i) * 8 / bitrate, 3)
    raise FileProblem("damaged")


# ---------------------------------------------------------------- MP4

_Atom = tuple[str, int, int]  # type, start and end of the contents
_CONTAINERS = {"moov", "trak", "mdia", "minf", "stbl", "udta", "ilst", "tref"}


def _atoms(f: IO[bytes], start: int, end: int) -> Iterator[_Atom]:
    pos, seen = start, 0
    while pos + 8 <= end and seen < 10_000:
        seen += 1
        f.seek(pos)
        head = f.read(16)
        if len(head) < 8:
            return
        size, body = int.from_bytes(head[:4]), pos + 8
        if size == 1 and len(head) == 16:
            size, body = int.from_bytes(head[8:16]), pos + 16
        elif size == 0:
            size = end - pos
        if size < body - pos or pos + size > end:
            return
        yield head[4:8].decode("latin-1"), body, pos + size
        pos += size


def _child(f: IO[bytes], parent: _Atom, *path: str) -> _Atom | None:
    current = parent
    for name in path:
        found = next((a for a in _atoms(f, current[1], current[2]) if a[0] == name), None)
        if found is None:
            return None
        current = found
    return current


def _body(f: IO[bytes], atom: _Atom | None, limit: int = MAX_ATOM) -> bytes:
    if atom is None or atom[2] - atom[1] > limit:
        return b""
    f.seek(atom[1])
    return f.read(atom[2] - atom[1])


def _header_time(data: bytes) -> tuple[int, int]:
    """(timescale, duration) of ``mvhd`` / ``mdhd``."""
    if len(data) >= 32 and data[0] == 1:
        return int.from_bytes(data[20:24]), int.from_bytes(data[24:32])
    if len(data) >= 20:
        return int.from_bytes(data[12:16]), int.from_bytes(data[16:20])
    return 0, 0


def read_mp4(path: Path) -> Probe:
    p = Probe(format="m4b")
    size = path.stat().st_size
    with path.open("rb") as f:
        moov = next((a for a in _atoms(f, 0, size) if a[0] == "moov"), None)
        if moov is None:
            raise FileProblem("damaged")
        scale, duration = _header_time(_body(f, _child(f, moov, "mvhd")))
        p.duration = round(duration / scale, 3) if scale and duration else None
        tracks = [a for a in _atoms(f, *moov[1:]) if a[0] == "trak"]
        kinds = {_track_kind(f, t) for t in tracks}
        if kinds & {"drms", "enca", "aavd", "p608"}:
            raise FileProblem("drm")
        if "soun" not in {_handler(f, t) for t in tracks}:
            raise FileProblem("unsupported_format")
        tags, cover = _mp4_tags(f, moov)
        p.cover = cover
        chapters = _track_chapters(f, tracks) or _nero_chapters(
            _body(f, _child(f, moov, "udta", "chpl"))
        )
    p.chapters = tidy_chapters(chapters, p.duration)
    p.year = year(tags.get("©day"))
    p.publisher = clean(tags.get("©pub") or tags.get("publisher"), 300)
    p.language = language(tags.get("language"))
    p.description = clean_text(tags.get("ldes") or tags.get("desc") or tags.get("©cmt"))
    p.track = number(tags.get("trkn"))
    p.disc = number(tags.get("disk"))
    tags["nrt"] = tags.get("©nrt", "")
    tags["mvnm"], tags["mvin"] = tags.get("©mvn", ""), tags.get("©mvi", "")
    return _finish(
        p,
        tags,
        album=tags.get("©alb"),
        title=tags.get("©nam"),
        artist=tags.get("©ART"),
        album_artist=tags.get("aART"),
        composer=tags.get("©wrt"),
    )


def _handler(f: IO[bytes], trak: _Atom) -> str:
    return _body(f, _child(f, trak, "mdia", "hdlr"), 4096)[8:12].decode("latin-1")


def _track_kind(f: IO[bytes], trak: _Atom) -> str:
    """The coding name in the sample description."""
    return _body(f, _child(f, trak, "mdia", "minf", "stbl", "stsd"))[12:16].decode("latin-1")


def _mp4_tags(f: IO[bytes], moov: _Atom) -> tuple[dict[str, str], bytes | None]:
    tags: dict[str, str] = {}
    cover: bytes | None = None
    meta = _child(f, moov, "udta", "meta")
    if meta is None:
        return tags, None
    # ``meta`` is a full box: four bytes of version and flags before its children
    ilst = _child(f, ("meta", meta[1] + 4, meta[2]), "ilst") or _child(f, meta, "ilst")
    if ilst is None:
        return tags, None
    for name, start, end in _atoms(f, ilst[1], ilst[2]):
        parts = {a[0]: a for a in _atoms(f, start, end)}
        data = _body(f, parts.get("data"), MAX_COVER + 8)
        if len(data) <= 8:
            continue
        value = data[8:]
        if name == "covr":
            cover = cover or value
        elif name in ("trkn", "disk"):
            tags[name] = str(int.from_bytes(value[2:4]))
        elif name == "----":
            label = _body(f, parts.get("name"), 4096)[4:].decode("utf-8", "replace")
            tags.setdefault(label.strip().lower(), value.decode("utf-8", "replace"))
        elif int.from_bytes(data[:4]) == 21:  # an integer
            tags[name] = str(int.from_bytes(value, signed=True))
        else:
            tags.setdefault(name, value.decode("utf-8", "replace"))
    return tags, cover


def _nero_chapters(data: bytes) -> list[tuple[float, str]]:
    out: list[tuple[float, str]] = []
    if len(data) < 9:
        return out
    pos = 9 if data[0] == 1 else 5
    while pos + 9 <= len(data) and len(out) < MAX_CHAPTERS:
        start = int.from_bytes(data[pos : pos + 8]) / 10_000_000
        length = data[pos + 8]
        out.append((start, data[pos + 9 : pos + 9 + length].decode("utf-8", "replace")))
        pos += 9 + length
    return out


def _table(data: bytes, fmt: str) -> list[Any]:
    """Rows of a table atom (version/flags, count, rows)."""
    if len(data) < 8:
        return []
    width = struct.calcsize(fmt)
    count = min(int.from_bytes(data[4:8]), (len(data) - 8) // width)
    return list(struct.iter_unpack(fmt, data[8 : 8 + count * width]))


def _track_chapters(f: IO[bytes], tracks: list[_Atom]) -> list[tuple[float, str]]:
    """QuickTime chapters: a text track that the sound track refers to."""
    wanted: set[int] = set()
    for t in tracks:
        if _handler(f, t) == "soun":
            ids = _body(f, _child(f, t, "tref", "chap"), 4096)
            wanted |= {int.from_bytes(ids[i : i + 4]) for i in range(0, len(ids) - 3, 4)}
    for t in tracks:
        tkhd = _body(f, _child(f, t, "tkhd"), 4096)
        track_id = int.from_bytes(tkhd[20:24] if tkhd[:1] == b"\x01" else tkhd[12:16])
        if track_id in wanted and _handler(f, t) in ("text", "sbtl"):
            return _text_samples(f, t)
    return []


def _text_samples(f: IO[bytes], trak: _Atom) -> list[tuple[float, str]]:
    scale, _ = _header_time(_body(f, _child(f, trak, "mdia", "mdhd")))
    stbl = _child(f, trak, "mdia", "minf", "stbl")
    if not scale or stbl is None:
        return []
    stsz = _body(f, _child(f, stbl, "stsz"))
    if len(stsz) < 12:
        return []
    fixed = int.from_bytes(stsz[4:8])
    count = min(int.from_bytes(stsz[8:12]), MAX_CHAPTERS)
    sizes = (
        [fixed] * count
        if fixed
        else [s for (s,) in struct.iter_unpack(">I", stsz[12 : 12 + (len(stsz) - 12) // 4 * 4])]
    )[:count]
    chunks = [c for (c,) in _table(_body(f, _child(f, stbl, "stco")), ">I")] or [
        c for (c,) in _table(_body(f, _child(f, stbl, "co64")), ">Q")
    ]
    runs = _table(_body(f, _child(f, stbl, "stsc")), ">III")
    offsets: list[int] = []
    for i, (first, per_chunk, _) in enumerate(runs):
        last = runs[i + 1][0] if i + 1 < len(runs) else len(chunks) + 1
        for chunk in range(first, min(last, len(chunks) + 1)):
            offset = chunks[chunk - 1]
            for _n in range(per_chunk):
                if len(offsets) >= len(sizes):
                    break
                offsets.append(offset)
                offset += sizes[len(offsets) - 1]
    starts: list[int] = []
    now = 0
    for times, delta in _table(_body(f, _child(f, stbl, "stts")), ">II"):
        for _n in range(min(times, MAX_CHAPTERS - len(starts))):
            starts.append(now)
            now += delta
    out: list[tuple[float, str]] = []
    for start, offset, size in zip(starts, offsets, sizes, strict=False):
        f.seek(offset)
        raw = f.read(min(size, 2000))
        length = int.from_bytes(raw[:2])
        body = raw[2 : 2 + length]
        wide = body[:2] in (b"\xfe\xff", b"\xff\xfe")
        out.append((start / scale, body.decode("utf-16" if wide else "utf-8", "replace")))
    return out


# ---------------------------------------------------------------- chapters


def tidy_chapters(found: list[tuple[float, str]], duration: float | None) -> list[dict[str, Any]]:
    """Sorted chapters inside the file; a single one says nothing and is dropped."""
    out: list[dict[str, Any]] = []
    for start, title in sorted(found, key=lambda c: c[0])[:MAX_CHAPTERS]:
        if start < 0 or (duration and start >= duration):
            continue
        if out and out[-1]["start"] == round(start, 3):
            continue
        out.append({"title": clean(title, 300) or "", "start": round(start, 3)})
    return out if len(out) > 1 else []
