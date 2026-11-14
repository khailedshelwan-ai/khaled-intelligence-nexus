"""Parsers for user-provided documents: PDF, DOCX, TXT/MD, CSV, JSON, HTML."""
from __future__ import annotations

import csv
import io
import json

from .fetcher import extract_html

SUPPORTED = {".pdf", ".docx", ".txt", ".md", ".csv", ".json", ".html", ".htm"}


class UnsupportedDocument(ValueError):
    pass


def parse_document(filename: str, data: bytes) -> dict:
    name = filename.lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in SUPPORTED:
        raise UnsupportedDocument(f"unsupported file type: {ext or 'none'}")
    title = filename
    if ext == ".pdf":
        from pypdf import PdfReader

        r = PdfReader(io.BytesIO(data))
        text = "\n".join((p.extract_text() or "") for p in r.pages)
        if r.metadata and r.metadata.title:
            title = r.metadata.title
    elif ext == ".docx":
        import docx

        d = docx.Document(io.BytesIO(data))
        text = "\n".join(p.text for p in d.paragraphs)
        if d.core_properties.title:
            title = d.core_properties.title
    elif ext in (".txt", ".md"):
        text = data.decode("utf-8", errors="replace")
    elif ext == ".csv":
        rows = list(csv.reader(io.StringIO(data.decode("utf-8", errors="replace"))))
        text = "\n".join(" | ".join(r) for r in rows)
    elif ext == ".json":
        obj = json.loads(data.decode("utf-8", errors="replace"))
        text = json.dumps(obj, ensure_ascii=False, indent=1)
    else:
        res = extract_html(data.decode("utf-8", errors="replace"))
        text, title = res["text"], res["title"] or filename
    return {"title": title, "text": text, "ext": ext}
