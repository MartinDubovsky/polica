"""Reads one PDF and prints what it found as JSON.

Run as a separate process (``python -I pdf_worker.py <file>``) with limits on
memory and processor time: PDFium is native code and PDFs come from anywhere.
Standard library and pypdfium2 only; nothing of the app is imported.
"""

import base64
import io
import json
import resource
import sys

MEMORY = 2 * 1024**3
CPU_SECONDS = 60
MAX_TEXT = 200_000


def main(path: str) -> dict[str, object]:
    import pypdfium2 as pdfium

    try:
        doc = pdfium.PdfDocument(path)
    except pdfium.PdfiumError as e:
        return {"error": "drm" if "password" in str(e).lower() else "damaged"}
    out: dict[str, object] = {"pages": len(doc)}
    out["info"] = doc.get_metadata_dict(skip_empty=True)
    count = len(doc)
    texts: list[str] = []
    for index in dict.fromkeys([*range(min(8, count)), *range(max(0, count - 2), count)]):
        try:
            texts.append(doc[index].get_textpage().get_text_bounded()[:20_000])
        except pdfium.PdfiumError:
            continue
    out["text"] = "\n".join(texts)[:MAX_TEXT]
    if count:
        try:
            page = doc[0]
            width, height = page.get_size()
            image = page.render(scale=min(1200 / max(width, height, 1), 4)).to_pil()
            buffer = io.BytesIO()
            image.convert("RGB").save(buffer, "JPEG", quality=88)
            out["cover"] = base64.b64encode(buffer.getvalue()).decode()
        except pdfium.PdfiumError, ValueError, MemoryError:
            pass
    return out


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    print(json.dumps(main(sys.argv[1])))
