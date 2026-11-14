"""Ingestion into the knowledge base with provenance, dedup and change tracking."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from ..db import jdump, row, utcnow
from ..nlp.text import clean_whitespace, content_hash, detect_language
from ..nlp.vectors import chunk_text, dense_literal, dense_projection, embed, to_blob
from ..security import detect_prompt_injection
from .reliability import classify


@dataclass
class Document:
    url: str | None
    title: str
    content: str
    collector: str
    published_at: str | None = None
    publisher_hint: str | None = None
    author: str | None = None
    full_text: bool = False
    meta: dict = field(default_factory=dict)


def canonical_url(url: str | None) -> str | None:
    if not url:
        return None
    from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

    p = urlparse(url)
    q = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith(("utm_", "at_", "ocid", "fbclid", "gclid"))]
    return urlunparse((p.scheme.lower(), (p.hostname or "").lower(), p.path.rstrip("/") or "/", "", urlencode(q), ""))


def store_document(conn: sqlite3.Connection, doc: Document) -> tuple[int, bool]:
    """Insert a document; returns (source_id, is_new). Exact duplicates (normalised content
    hash) are not re-inserted. A changed page at a known URL is recorded as a new version."""
    text = clean_whitespace(doc.content)
    if not text:
        raise ValueError("empty document")
    h = content_hash(text)
    existing = row(conn, "SELECT id FROM sources WHERE content_hash=?", (h,))
    curl = canonical_url(doc.url)
    if existing:
        return existing["id"], False
    if curl:
        prev = row(conn, "SELECT id, content_hash FROM sources WHERE canonical_url=? ORDER BY id DESC LIMIT 1", (curl,))
        if prev:
            conn.execute("INSERT INTO source_versions (canonical_url, content_hash, checked_at, note) VALUES (?,?,?,?)",
                         (curl, h, utcnow(), f"content changed since source #{prev['id']}"))
        else:
            conn.execute("INSERT INTO source_versions (canonical_url, content_hash, checked_at, note) VALUES (?,?,?,?)",
                         (curl, h, utcnow(), "first capture"))
    cls = classify(doc.url, doc.publisher_hint)
    publisher = doc.publisher_hint if cls["source_type"] in ("aggregator", "unknown") and doc.publisher_hint else cls["publisher"]
    if cls["source_type"] == "aggregator" and doc.publisher_hint:
        # syndicated copy on an aggregator: grade by the original publisher if known
        orig = classify(None, doc.publisher_hint)
        if orig["reliability"] != "F":
            cls = {**orig, "domain": cls["domain"]}
            publisher = orig["publisher"]
    flags = []
    inj = detect_prompt_injection(text)
    if inj:
        flags.append("possible_prompt_injection")
    if not doc.full_text:
        flags.append("snippet_only")
    meta = {**doc.meta, "state_affiliation": cls.get("state_affiliation"), "injection_matches": inj}
    cur = conn.execute(
        """INSERT INTO sources (url, canonical_url, domain, publisher, source_type, reliability, title, author,
           published_at, retrieved_at, language, content, content_hash, origin_group, collector, full_text, flags, meta)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (doc.url, curl, cls["domain"], publisher, cls["source_type"], cls["reliability"], doc.title[:500], doc.author,
         doc.published_at, utcnow(), detect_language(text), text, h, None, doc.collector, int(doc.full_text), jdump(flags), jdump(meta)),
    )
    sid = cur.lastrowid
    chunks = chunk_text(f"{doc.title}\n{text}")
    if chunks:
        vecs = embed(chunks)
        if getattr(conn, "dialect", "sqlite") == "postgres":
            conn.executemany(
                "INSERT INTO chunks (source_id, idx, text, vec, embedding) VALUES (?,?,?,?,CAST(? AS vector))",
                [(sid, i, c, to_blob(vecs[i]), dense_literal(dense_projection(vecs[i]))) for i, c in enumerate(chunks)],
            )
        else:
            conn.executemany("INSERT INTO chunks (source_id, idx, text, vec) VALUES (?,?,?,?)",
                             [(sid, i, c, to_blob(vecs[i])) for i, c in enumerate(chunks)])
    return sid, True


def link_source(conn, investigation_id: int, source_id: int, provenance: str, query: str | None = None) -> bool:
    cur = conn.execute("INSERT OR IGNORE INTO investigation_sources VALUES (?,?,?,?,?)",
                       (investigation_id, source_id, utcnow(), provenance, query))
    return cur.rowcount > 0


def near_duplicate_title(title: str, seen: list[str], threshold: int = 92) -> bool:
    """Fuzzy title dedup across feeds (rapidfuzz token-set ratio)."""
    return any(fuzz.token_set_ratio(title, s) >= threshold for s in seen)
