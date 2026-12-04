"""Hybrid knowledge-base search: SQLite FTS5 (BM25) + local vector similarity, fused with
Reciprocal Rank Fusion. Results always carry provenance (URL, publisher, timestamps)."""
from __future__ import annotations

import re

import numpy as np

from .db import rows
from .nlp.vectors import dense_literal, dense_projection, embed, from_blobs


def fts_search(conn, q: str, limit: int = 50, inv_id: int | None = None) -> list[int]:
    terms = [t for t in re.findall(r"[\w\u0600-\u06FF]+", q) if len(t) > 1]
    if not terms:
        return []
    if getattr(conn, "dialect", "sqlite") == "postgres":
        qtext = " ".join(terms)
        sql = """SELECT id FROM sources
                 WHERE to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(content, ''))
                       @@ plainto_tsquery('simple', ?)
                 ORDER BY ts_rank(to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(content, '')),
                                  plainto_tsquery('simple', ?)) DESC
                 LIMIT ?"""
        ids = [r["id"] for r in rows(conn, sql, (qtext, qtext, limit * 2))]
    else:
        expr = " OR ".join(f'"{t}"' for t in terms)
        sql = "SELECT rowid id FROM sources_fts WHERE sources_fts MATCH ? ORDER BY bm25(sources_fts) LIMIT ?"
        ids = [r["id"] for r in rows(conn, sql, (expr, limit * 2))]
    if inv_id:
        allowed = {r["source_id"] for r in rows(conn, "SELECT source_id FROM investigation_sources WHERE investigation_id=?", (inv_id,))}
        ids = [i for i in ids if i in allowed]
    return ids[:limit]


def _pgvector_search(conn, q: str, limit: int, inv_id: int | None) -> list[tuple[int, float, str]]:
    lit = dense_literal(dense_projection(embed([q])))
    if inv_id:
        sql = """SELECT c.source_id, c.text, (1 - (c.embedding <=> CAST(? AS vector))) AS sim
                 FROM chunks c JOIN investigation_sources i ON i.source_id=c.source_id
                 WHERE i.investigation_id=? AND c.embedding IS NOT NULL
                 ORDER BY c.embedding <=> CAST(? AS vector) LIMIT ?"""
        ch = rows(conn, sql, (lit, inv_id, lit, limit * 4))
    else:
        sql = """SELECT source_id, text, (1 - (embedding <=> CAST(? AS vector))) AS sim
                 FROM chunks WHERE embedding IS NOT NULL
                 ORDER BY embedding <=> CAST(? AS vector) LIMIT ?"""
        ch = rows(conn, sql, (lit, lit, limit * 4))
    best: dict[int, tuple[float, str]] = {}
    for c in ch:
        sid = c["source_id"]
        if sid not in best:
            best[sid] = (float(c["sim"]), c["text"])
    return [(sid, s, t) for sid, (s, t) in list(best.items())[:limit]]


def vector_search(conn, q: str, limit: int = 50, inv_id: int | None = None) -> list[tuple[int, float, str]]:
    if getattr(conn, "dialect", "sqlite") == "postgres":
        return _pgvector_search(conn, q, limit, inv_id)
    if inv_id:
        ch = rows(conn, "SELECT c.source_id, c.text, c.vec FROM chunks c JOIN investigation_sources i ON i.source_id=c.source_id WHERE i.investigation_id=?", (inv_id,))
    else:
        ch = rows(conn, "SELECT source_id, text, vec FROM chunks")
    if not ch:
        return []
    M = from_blobs([c["vec"] for c in ch])
    qv = embed([q])
    sims = np.asarray((M @ qv.T).todense()).ravel()
    best: dict[int, tuple[float, str]] = {}
    for idx in np.argsort(-sims)[: limit * 4]:
        sid = ch[idx]["source_id"]
        if sid not in best:
            best[sid] = (float(sims[idx]), ch[idx]["text"])
    return [(sid, s, t) for sid, (s, t) in sorted(best.items(), key=lambda x: -x[1][0])[:limit]]


def hybrid_search(conn, q: str, limit: int = 20, inv_id: int | None = None) -> list[dict]:
    fts = fts_search(conn, q, 50, inv_id)
    vec = vector_search(conn, q, 50, inv_id)
    score: dict[int, float] = {}
    for r, sid in enumerate(fts):
        score[sid] = score.get(sid, 0) + 1 / (60 + r)
    snippets = {}
    for r, (sid, s, text) in enumerate(vec):
        score[sid] = score.get(sid, 0) + 1 / (60 + r)
        snippets[sid] = (s, text)
    top = sorted(score, key=lambda s: -score[s])[:limit]
    if not top:
        return []
    meta = {r["id"]: r for r in rows(conn, f"SELECT id, url, title, publisher, reliability, published_at, retrieved_at, language, content FROM sources WHERE id IN ({','.join('?'*len(top))})", top)}
    invs = {}
    for r in rows(conn, f"SELECT source_id, investigation_id, provenance FROM investigation_sources WHERE source_id IN ({','.join('?'*len(top))})", top):
        invs.setdefault(r["source_id"], []).append({"investigation_id": r["investigation_id"], "provenance": r["provenance"]})
    out = []
    for sid in top:
        m = meta[sid]
        snip = snippets.get(sid, (None, m["content"][:300]))[1][:300]
        out.append({"source_id": sid, "score": round(score[sid], 5), "fts": sid in fts, "vector_similarity": round(snippets[sid][0], 3) if sid in snippets else None,
                    "title": m["title"], "url": m["url"], "publisher": m["publisher"], "reliability": m["reliability"], "published_at": m["published_at"],
                    "retrieved_at": m["retrieved_at"], "language": m["language"], "snippet": snip, "investigations": invs.get(sid, [])})
    return out
