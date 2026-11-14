"""Evidence Collection Agent — records each linked source as a document in the ledger.

Collection itself happens in the OSINT Research agent. This step makes the document
inventory explicit and idempotent so later agents and the UI share one list.
"""
from __future__ import annotations

from ..db import row, utcnow
from .base import Agent, AgentResult, Context, check


class EvidenceCollectionAgent(Agent):
    name = "evidence"
    title = "Evidence Collection Agent"
    responsibility = "Register every source linked to the investigation as a document with collection time and provenance."
    inputs = ["investigation_sources", "sources"]
    outputs = ["documents"]
    criteria = ["every linked source has a document row", "collected_at is recorded"]
    depends_on = ["research"]

    def run(self, ctx: Context) -> AgentResult:
        n = 0
        with ctx.conn() as conn:
            for s in ctx.sources(conn):
                if row(conn, "SELECT id FROM documents WHERE investigation_id=? AND source_id=?", (ctx.investigation_id, s["id"])):
                    continue
                conn.execute(
                    """INSERT INTO documents (investigation_id, source_id, title, url, filename, collector, mime, bytes, collected_at, full_text)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (ctx.investigation_id, s["id"], s.get("title"), s.get("url"), None, s.get("collector"),
                     "text/html" if s.get("url") else "text/plain", len(s.get("content") or ""), s.get("retrieved_at") or utcnow(),
                     int(bool(s.get("full_text")))),
                )
                n += 1
        return AgentResult(f"Registered {n} documents in the evidence collection.", {"documents": n})

    def evaluate(self, ctx, result):
        with ctx.conn() as conn:
            srcs = row(conn, "SELECT COUNT(*) n FROM investigation_sources WHERE investigation_id=?", (ctx.investigation_id,))["n"]
            docs = row(conn, "SELECT COUNT(*) n FROM documents WHERE investigation_id=?", (ctx.investigation_id,))["n"]
        return {"passed": docs >= srcs, "checks": [check("documents_cover_sources", docs >= srcs, f"{docs} documents / {srcs} sources")]}
