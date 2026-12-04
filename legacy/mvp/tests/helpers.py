from app.agents.base import AgentResult
from app.collection.store import Document, link_source, store_document
from tests.conftest import SYNTHETIC_DOCS


def synthetic_research_run(self, ctx):
    """Replacement for ResearchAgent.run that ingests the SYNTHETIC corpus (no network)."""
    n = 0
    with ctx.conn() as conn:
        for d in SYNTHETIC_DOCS:
            sid, new = store_document(conn, Document(url=d["url"], title=d["title"], content=d["content"], collector="synthetic_fixture",
                                                     published_at=d["published_at"], publisher_hint=d["publisher_hint"], full_text=True))
            link_source(conn, ctx.investigation_id, sid, "retrieved" if new else "knowledge_base", "synthetic")
            n += 1
    return AgentResult(f"ingested {n} synthetic docs", {"new_sources": n, "collector_issues": []})


def patch_research(monkeypatch):
    from app.agents.research import ResearchAgent

    monkeypatch.setattr(ResearchAgent, "run", synthetic_research_run)
