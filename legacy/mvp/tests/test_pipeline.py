"""End-to-end orchestrator run over the SYNTHETIC corpus (no network)."""
from pathlib import Path

from app.agents import orchestrator
from app.agents.reporting import qc_report
from app.db import get_conn, jload, row, rows
from app.reports.i18n import SECTIONS
from app.services import create_investigation
from tests.helpers import patch_research


def _run(monkeypatch, **params):
    patch_research(monkeypatch)
    inv = create_investigation("Synthetic Gulf test", "Iran Saudi Arabia strike threat", params={"languages": ["en", "ar"], "pdf": False, **params})
    assert orchestrator.start(inv, background=False) == "finished"
    return inv


def test_full_pipeline_all_agents_succeed_and_report_passes_qc(monkeypatch):
    inv = _run(monkeypatch)
    with get_conn() as conn:
        runs = {r["agent"]: r for r in rows(conn, "SELECT * FROM agent_runs WHERE investigation_id=?", (inv,))}
        assert set(runs) == {a.name for a in orchestrator.AGENTS}
        assert all(r["status"] == "succeeded" for r in runs.values()), {k: (v["status"], v["error"]) for k, v in runs.items()}
        assert row(conn, "SELECT status FROM investigations WHERE id=?", (inv,))["status"] == "completed"
        reps = rows(conn, "SELECT * FROM reports WHERE investigation_id=?", (inv,))
        assert {r["language"] for r in reps} == {"en", "ar"} and all(r["qc_status"] == "passed" for r in reps)
        for r in reps:
            text = Path(r["markdown_path"]).read_text(encoding="utf-8")
            assert all(f"## {i + 1}. {s}" in text for i, s in enumerate(SECTIONS[r["language"]]))
            assert Path(r["docx_path"]).exists() and Path(r["html_path"]).exists()
        ar_html = Path([r for r in reps if r["language"] == "ar"][0]["html_path"]).read_text(encoding="utf-8")
        assert 'dir="rtl"' in ar_html


def test_syndicated_copies_share_origin_and_do_not_count_as_independent(monkeypatch):
    inv = _run(monkeypatch)
    with get_conn() as conn:
        g = {r["url"]: r["origin_group"] for r in rows(conn, "SELECT url, origin_group FROM sources")}
        assert g["https://www.reuters.com/world/synthetic-1"] == g["https://www.msn.com/en-us/news/synthetic-copy"] == "wire:reuters"
        # every verified fact must have ≥2 independent origin groups
        assert row(conn, "SELECT COUNT(*) n FROM claims WHERE investigation_id=? AND epistemic_label='verified_fact' AND independent_sources<2", (inv,))["n"] == 0


def test_contradictions_detected_numeric_and_denial(monkeypatch):
    inv = _run(monkeypatch)
    with get_conn() as conn:
        reasons = [r["reason"] for r in rows(conn, """SELECT ce.reason FROM claim_evidence ce JOIN claims c ON c.id=ce.claim_id
                                                     WHERE c.investigation_id=? AND ce.stance='contradicts'""", (inv,))]
        assert any("numeric conflict" in r for r in reasons), reasons
        assert any("negation" in r for r in reasons), reasons
        assert row(conn, "SELECT COUNT(*) n FROM claims WHERE investigation_id=? AND epistemic_label='contested'", (inv,))["n"] > 0


def test_relationships_evidence_and_cooccurrence_labelling(monkeypatch):
    inv = _run(monkeypatch)
    with get_conn() as conn:
        rels = rows(conn, """SELECT r.*, a.canonical_name an, b.canonical_name bn FROM relationships r JOIN entities a ON a.id=r.src_entity_id
                             JOIN entities b ON b.id=r.dst_entity_id WHERE r.investigation_id=?""", (inv,))
        assert any(r["rel_type"] == "MET_WITH" for r in rels)
        assert all(r["excerpt"] for r in rels)
        assert all(r["verification_status"] == "co_occurrence_only" for r in rels if r["rel_type"] == "CO_MENTIONED")
        for r in rels:  # provenance: excerpt verbatim in the cited source
            src = row(conn, "SELECT content, title FROM sources WHERE id=?", (r["source_id"],))
            assert r["excerpt"] in src["content"] or r["excerpt"] in src["title"]


def test_timeline_strategic_and_redteam_outputs(monkeypatch):
    inv = _run(monkeypatch)
    with get_conn() as conn:
        ev = rows(conn, "SELECT * FROM events WHERE investigation_id=?", (inv,))
        assert ev and all(e["date_precision"] in ("day", "publication_proxy") for e in ev)
        assert any(e["event_date"] == "2026-11-09" for e in ev)  # "on Monday" relative to 2026-11-10/11 publications
        hyps = [jload(f["payload"]) for f in rows(conn, "SELECT payload FROM findings WHERE investigation_id=? AND kind='hypothesis'", (inv,))]
        assert len(hyps) == 3
        for h in hyps:
            assert {"horizon_days", "key_assumptions", "indicators", "alternative_explanations", "likelihood", "invalidation_conditions"} <= set(h)
        assert all(f["confidence"] == "low" for f in rows(conn, "SELECT confidence FROM findings WHERE investigation_id=? AND kind='hypothesis'", (inv,)))
        rt = rows(conn, "SELECT title FROM findings WHERE investigation_id=? AND kind='redteam'", (inv,))
        assert any("contradictions" in r["title"].lower() for r in rt)
        narr = rows(conn, "SELECT payload FROM findings WHERE investigation_id=? AND agent='influence'", (inv,))
        assert narr and all("caveat" in jload(n["payload"]) for n in narr)


def test_quality_control_catches_fabrication(monkeypatch):
    inv = _run(monkeypatch)
    with get_conn() as conn:
        rep = row(conn, "SELECT * FROM reports WHERE investigation_id=? AND language='en'", (inv,))
        text = Path(rep["markdown_path"]).read_text(encoding="utf-8")
        assert qc_report(conn, inv, text, "en")["passed"]
        tampered = text + "\n- **[VERIFIED FACT]** “Iran signed a secret pact with Atlantis” [S9999] see [x](https://fabricated.example/news)\n"
        res = qc_report(conn, inv, tampered, "en")
        checks = {i["check"] for i in res["issues"]}
        assert not res["passed"] and {"citation_integrity", "excerpt_fidelity", "url_provenance"} <= checks
        assert "completeness" in {i["check"] for i in qc_report(conn, inv, text.replace("## 12.", "## XII."), "en")["issues"]}


def test_failed_qc_requests_human_approval(monkeypatch):
    from app.agents import reporting

    monkeypatch.setattr(reporting, "qc_report", lambda *a, **k: {"passed": False, "issues": [{"check": "forced", "detail": "test"}], "stats": {"citations": 0, "quotes_checked": 0, "urls_checked": 0}})
    inv = _run(monkeypatch)
    with get_conn() as conn:
        assert row(conn, "SELECT status FROM investigations WHERE id=?", (inv,))["status"] == "needs_review"
        assert row(conn, "SELECT action FROM approvals WHERE investigation_id=? AND status='pending'", (inv,))["action"] == "publish_report"


def test_critical_agent_failure_blocks_dependents(monkeypatch):
    from app.agents.entity import EntityAgent

    def boom(self, ctx):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(EntityAgent, "run", boom)
    patch_research(monkeypatch)
    inv = create_investigation("fail", "Iran", params={"pdf": False})
    orchestrator.start(inv, background=False)
    with get_conn() as conn:
        st = {r["agent"]: r["status"] for r in rows(conn, "SELECT agent, status FROM agent_runs WHERE investigation_id=?", (inv,))}
        assert st["entity"] == "failed" and st["verification"] == "pending"
        assert row(conn, "SELECT status FROM investigations WHERE id=?", (inv,))["status"] == "failed"


def test_knowledge_base_reuse_marks_historical_records(monkeypatch):
    inv1 = _run(monkeypatch)
    inv2 = _run(monkeypatch)
    with get_conn() as conn:
        prov = {r["provenance"] for r in rows(conn, "SELECT provenance FROM investigation_sources WHERE investigation_id=?", (inv2,))}
        assert prov == {"knowledge_base"}
        assert row(conn, "SELECT COUNT(*) n FROM investigation_sources WHERE investigation_id=?", (inv1,))["n"] > 0


def test_topological_order_respects_dependencies():
    order = orchestrator.topo_order()
    for a in orchestrator.AGENTS:
        for d in a.depends_on:
            assert order.index(d) < order.index(a.name)


def test_corroboration_requires_same_time_frame_and_matching_counts():
    from app.agents.verification import _days_apart, quantities, stance

    assert quantities("intercepted two drones and 3 missiles") == [(2.0, "drone"), (3.0, "missile")]
    assert stance("The coalition intercepted two drones toward Riyadh", "The coalition intercepted three drones toward Riyadh", 0.6)[0] == "contradicts"
    assert stance("The coalition intercepted two drones toward Riyadh", "The coalition intercepted 2 drones toward Riyadh", 0.6)[0] == "supports"
    assert _days_apart("2026-11-01T00:00:00+00:00", "2026-11-05T00:00:00+00:00") == 4


def test_similar_reports_days_apart_do_not_corroborate(monkeypatch):
    from app.agents.base import AgentResult
    from app.agents.research import ResearchAgent
    from app.collection.store import Document, link_source, store_document

    def run(self, ctx):
        with ctx.conn() as conn:
            for i, (url, day) in enumerate([("https://www.reuters.com/a", "01"), ("https://www.bbc.co.uk/b", "09")]):
                sid, _ = store_document(conn, Document(url=url, title=f"SYNTHETIC {i}", collector="synthetic", full_text=True,
                                                       published_at=f"2026-11-{day}T10:00:00+00:00",
                                                       content=f"SYNTHETIC: The coalition said it intercepted drones launched by the Houthis toward Riyadh. Item {i}."))
                link_source(conn, ctx.investigation_id, sid, "retrieved")
        return AgentResult("ok", {"collector_issues": []})

    monkeypatch.setattr(ResearchAgent, "run", run)
    inv = create_investigation("window", "Houthis Riyadh drones", params={"pdf": False})
    orchestrator.start(inv, background=False)
    with get_conn() as conn:
        assert row(conn, """SELECT COUNT(*) n FROM claim_evidence ce JOIN claims c ON c.id=ce.claim_id WHERE c.investigation_id=?""", (inv,))["n"] == 0
        assert row(conn, "SELECT COUNT(*) n FROM claims WHERE investigation_id=? AND epistemic_label='verified_fact'", (inv,))["n"] == 0
