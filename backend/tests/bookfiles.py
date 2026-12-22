"""Small invented ebook and audiobook files for tests."""

import io
import struct
import zipfile
from typing import Any
from xml.sax.saxutils import escape

from PIL import Image

ISBN = "9788081234569"


def jpeg(color: tuple[int, int, int] = (60, 90, 160)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (300, 450), color).save(out, "JPEG")
    return out.getvalue()


def opf(
    title: str,
    authors: list[str],
    *,
    isbn: str | None = None,
    language: str = "sk",
    extra: str = "",
    manifest: str = "",
    spine: str = "",
) -> str:
    people = "".join(f'<dc:creator opf:role="aut">{escape(a)}</dc:creator>' for a in authors)
    number = f"<dc:identifier>urn:isbn:{isbn}</dc:identifier>" if isbn else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" xmlns:opf="http://www.idpf.org/2007/opf"
 xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0" unique-identifier="id">
<metadata><dc:identifier id="id">urn:uuid:1</dc:identifier>{number}
<dc:title>{escape(title)}</dc:title>{people}<dc:language>{language}</dc:language>{extra}</metadata>
<manifest>{manifest}</manifest><spine>{spine}</spine></package>"""


def epub(
    title: str = "Hvezdár z prístavu",
    authors: list[str] | None = None,
    *,
    isbn: str | None = None,
    text: str = "Bola raz jedna hviezda.",
    cover: bytes | None = None,
    extra: str = "",
    files: dict[str, bytes | str] | None = None,
    chapters: int = 1,
) -> bytes:
    manifest, spine = "", ""
    if cover:
        manifest += '<item id="cov" href="img/c.jpg" media-type="image/jpeg"/>'
        extra += '<meta name="cover" content="cov"/>'
    for n in range(1, chapters + 1):
        manifest += f'<item id="c{n}" href="c{n}.xhtml" media-type="application/xhtml+xml"/>'
        spine += f'<itemref idref="c{n}"/>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" '
            'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            '<rootfile full-path="OEBPS/b.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>",
        )
        zf.writestr(
            "OEBPS/b.opf",
            opf(
                title,
                ["Eva Lesná"] if authors is None else authors,
                isbn=isbn,
                extra=extra,
                manifest=manifest,
                spine=spine,
            ),
        )
        for n in range(1, chapters + 1):
            zf.writestr(
                f"OEBPS/c{n}.xhtml",
                '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>K</title></head>'
                f"<body><h1>Kapitola {n}</h1><p>{escape(text)}</p></body></html>",
            )
        if cover:
            zf.writestr("OEBPS/img/c.jpg", cover)
        for name, data in (files or {}).items():
            zf.writestr(name, data)
    return out.getvalue()


def pdf(text: str = "ISBN 978-80-8123-456-9", title: str | None = None, author: str = "") -> bytes:
    stream = f"BT /F1 18 Tf 40 700 Td ({text}) Tj ET".encode("latin-1", "replace")
    info = f"<< /Title ({title}) /Author ({author}) >>" if title else "<< >>"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        info.encode("latin-1", "replace"),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer << /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        start,
    )
    return bytes(out)


def _syncsafe(n: int) -> bytes:
    return bytes((n >> s) & 0x7F for s in (21, 14, 7, 0))


def _frame(name: str, body: bytes) -> bytes:
    return name.encode() + _syncsafe(len(body)) + b"\0\0" + body


def _text(name: str, value: str) -> bytes:
    return _frame(name, b"\x03" + value.encode())


def mp3(
    seconds: int = 4,
    *,
    cover: bytes | None = None,
    chapters: list[tuple[int, str]] | None = None,
    **tags: str,
) -> bytes:
    """An ID3v2.4 tag and silent 128 kbit/s frames."""
    frames = b"".join(_text(k, v) for k, v in tags.items())
    if cover:
        frames += _frame("APIC", b"\x03image/jpeg\0\x03\0" + cover)
    for i, (start, title) in enumerate(chapters or []):
        times = struct.pack(">IIII", start * 1000, start * 1000 + 1, 0xFFFFFFFF, 0xFFFFFFFF)
        frames += _frame("CHAP", f"ch{i}".encode() + b"\0" + times + _text("TIT2", title))
    audio = (b"\xff\xfb\x90\x00" + b"\0" * 413) * round(seconds * 44100 / 1152)
    return b"ID3\x04\0\0" + _syncsafe(len(frames)) + frames + audio


def atom(name: str, *parts: bytes) -> bytes:
    body = b"".join(parts)
    return struct.pack(">I", len(body) + 8) + name.encode("latin-1") + body


def m4b(
    seconds: int = 60,
    *,
    chapters: list[tuple[int, str]] | None = None,
    codec: str = "mp4a",
    cover: bytes | None = None,
    **tags: Any,
) -> bytes:
    """Headers of an audiobook without any sound."""

    def head(n: int) -> bytes:
        return bytes(12) + struct.pack(">II", 1000, n * 1000) + bytes(80)

    def data(value: bytes, kind: int) -> bytes:
        return atom("data", struct.pack(">II", kind, 0), value)

    names = {"title": "©nam", "album": "©alb", "artist": "©ART", "narrator": "©nrt", "day": "©day"}
    items = [atom(names[k], data(str(v).encode(), 1)) for k, v in tags.items()]
    if cover:
        items.append(atom("covr", data(cover, 13)))
    chpl = b"\x01" + bytes(3) + bytes(4) + bytes([len(chapters or [])])
    for start, title in chapters or []:
        raw = title.encode()
        chpl += struct.pack(">QB", start * 10_000_000, len(raw)) + raw
    stsd = bytes(4) + struct.pack(">I", 1) + atom(codec, bytes(28))
    trak = atom(
        "trak",
        atom("tkhd", bytes(84)),
        atom(
            "mdia",
            atom("mdhd", head(seconds)),
            atom("hdlr", bytes(8) + b"soun" + bytes(12)),
            atom("minf", atom("stbl", atom("stsd", stsd))),
        ),
    )
    udta = atom(
        "udta",
        atom("meta", bytes(4), atom("hdlr", bytes(24)), atom("ilst", *items)),
        *([atom("chpl", chpl)] if chapters else []),
    )
    return atom("ftyp", b"M4B \0\0\0\0isom") + atom("moov", atom("mvhd", head(seconds)), trak, udta)
