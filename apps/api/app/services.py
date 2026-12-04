"""Application services shared by the API and CLI scripts."""
from __future__ import annotations

from .collection.documents import parse_document
from .collection.store import Document, link_source, store_document
from .db import audit, get_conn, jdump, row, utcnow


def create_investigation(title: str, query: str, subject_type: str = "topic", language: str = "en", params: dict | None = None,
                         actor: str | None = None) -> int:
    with get_conn() as conn:
        cur = conn.execute("""INSERT INTO investigations (title, query, subject_type, language, status, params, created_by, created_at, updated_at)
                              VALUES (?,?,?,?,?,?,?,?,?)""", (title, query, subject_type, language, "created", jdump(params or {}), actor, utcnow(), utcnow()))
        audit(conn, actor, "investigation.create", {"id": cur.lastrowid, "title": title})
        return cur.lastrowid


def ingest_file(inv_id: int, filename: str, data: bytes, actor: str | None = None) -> dict:
    parsed = parse_document(filename, data)
    with get_conn() as conn:
        if not row(conn, "SELECT id FROM investigations WHERE id=?", (inv_id,)):
            raise KeyError(inv_id)
        sid, new = store_document(conn, Document(url=None, title=parsed["title"], content=parsed["text"], collector="user_file",
                                                 full_text=True, publisher_hint="User-provided document", meta={"filename": filename}))
        link_source(conn, inv_id, sid, "retrieved" if new else "knowledge_base", f"upload:{filename}")
        if not row(conn, "SELECT id FROM documents WHERE investigation_id=? AND source_id=?", (inv_id, sid)):
            conn.execute(
                """INSERT INTO documents (investigation_id, source_id, title, url, filename, collector, mime, bytes, collected_at, full_text)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (inv_id, sid, parsed["title"], None, filename, "user_file", "application/octet-stream", len(data), utcnow(), 1),
            )
        audit(conn, actor, "source.upload", {"investigation": inv_id, "source": sid, "filename": filename})
    return {"source_id": sid, "new": new, "chars": len(parsed["text"])}
