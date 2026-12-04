"""Intelligence Reporting Agent + Quality Control Agent."""
from __future__ import annotations

import re
from pathlib import Path

from ..config import get_settings
from ..db import jdump, jload, utcnow
from ..reports.builder import render
from ..reports.i18n import SECTIONS
from .base import Agent, AgentResult, Context, check, row, rows

QUOTE_RX = re.compile(r"“([^”]+)”")
CITE_RX = re.compile(r"\[S(\d+)\]")
URL_RX = re.compile(r"\]\((https?://[^)\s]+)\)")
LABEL_RX = re.compile(r"\*\*\[(VERIFIED FACT|REPORTED CLAIM|CONTESTED|ASSESSMENT|HYPOTHESIS|UNKNOWN|حقيقة مؤكدة|ادعاء منقول|متنازع عليه|تقييم تحليلي|فرضية|غير معروف)")


class ReportingAgent(Agent):
    name = "reporting"
    title = "Reporting Agent"
    responsibility = "Combine findings into structured 16-section reports (EN/AR) with citations; export MD/HTML/DOCX/PDF."
    inputs = ["all persisted investigation data"]
    outputs = ["report files", "reports table rows (pending QC)"]
    criteria = ["all 16 sections present", "built only from persisted data"]
    depends_on = ["redteam"]

    def run(self, ctx: Context) -> AgentResult:
        langs = ctx.params.get("report_languages") or (["en", "ar"] if "ar" in (ctx.params.get("languages") or []) else ["en"])
        out_dir = Path(get_settings().reports_dir) / f"inv_{ctx.investigation_id}"
        made = []
        with ctx.conn() as conn:
            for lang in langs:
                r = render(conn, ctx.investigation_id, lang, out_dir, pdf=ctx.params.get("pdf", True))
                cur = conn.execute("""INSERT INTO reports (investigation_id, language, created_at, qc_status, qc, markdown_path, html_path, docx_path, pdf_path)
                                      VALUES (?,?,?,?,?,?,?,?,?)""", (ctx.investigation_id, lang, utcnow(), "pending", "{}", r["markdown_path"], r["html_path"], r["docx_path"], r["pdf_path"]))
                made.append({"id": cur.lastrowid, "lang": lang, "md": r["markdown_path"], "pdf": bool(r["pdf_path"])})
        return AgentResult(f"Generated {len(made)} report(s): {', '.join(m['lang'] for m in made)} (PDF: {all(m['pdf'] for m in made)}).", {"reports": made})

    def evaluate(self, ctx, result):
        ok = True
        for m in result.metrics["reports"]:
            text = Path(m["md"]).read_text(encoding="utf-8")
            ok &= all(f"## {i + 1}. {s}" in text for i, s in enumerate(SECTIONS[m["lang"]]))
        return {"passed": ok, "checks": [check("sections_complete", ok)]}


def qc_report(conn, inv_id: int, md_text: str, lang: str) -> dict:
    """Citation integrity, excerpt fidelity, URL provenance, completeness, labelling."""
    srcs = {r["id"]: r for r in rows(conn, """SELECT s.id, s.content, s.title, s.url FROM sources s JOIN investigation_sources i ON i.source_id=s.id
                                              WHERE i.investigation_id=?""", (inv_id,))}
    issues = []
    cited = {int(x) for x in CITE_RX.findall(md_text)}
    unknown = sorted(cited - set(srcs))
    if unknown:
        issues.append({"check": "citation_integrity", "detail": f"citations to sources not in investigation: {unknown[:10]}"})
    all_text = "\n".join((s["content"] or "") + "\n" + (s["title"] or "") for s in srcs.values())
    bad_quotes = [qt[:60] for qt in QUOTE_RX.findall(md_text) if qt.replace('"', "") not in all_text.replace("“", '"').replace("”", '"').replace('"', "")]
    if bad_quotes:
        issues.append({"check": "excerpt_fidelity", "detail": f"{len(bad_quotes)} quoted excerpts not found verbatim", "examples": bad_quotes[:5]})
    known_urls = {s["url"] for s in srcs.values() if s["url"]}
    bad_urls = [u for u in URL_RX.findall(md_text) if u not in known_urls]
    if bad_urls:
        issues.append({"check": "url_provenance", "detail": f"{len(bad_urls)} URLs not from collected sources", "examples": bad_urls[:5]})
    missing = [s for i, s in enumerate(SECTIONS[lang]) if f"## {i + 1}. {s}" not in md_text]
    if missing:
        issues.append({"check": "completeness", "detail": f"missing sections: {missing}"})
    findings_sec = md_text.split("## 2.")[1].split("## 3.")[0] if "## 2." in md_text else ""
    unlabeled = [ln for ln in findings_sec.splitlines() if ln.startswith("- ") and not LABEL_RX.search(ln)]
    if unlabeled:
        issues.append({"check": "epistemic_labels", "detail": f"{len(unlabeled)} findings without epistemic label"})
    bad_ver = row(conn, "SELECT COUNT(*) n FROM claims WHERE investigation_id=? AND epistemic_label='verified_fact' AND independent_sources<2", (inv_id,))["n"]
    if bad_ver:
        issues.append({"check": "verification_rule", "detail": f"{bad_ver} verified facts lack 2 independent origins"})
    if not srcs:
        issues.append({"check": "evidence_base", "detail": "no sources"})
    return {"passed": not issues, "issues": issues, "stats": {"citations": len(cited), "quotes_checked": len(QUOTE_RX.findall(md_text)),
                                                              "urls_checked": len(URL_RX.findall(md_text))}}


class QualityControlAgent(Agent):
    name = "quality"
    title = "Quality Control Agent"
    responsibility = "Check factual consistency, citation integrity, completeness and analytic quality before publication."
    inputs = ["generated reports", "sources", "claims"]
    outputs = ["QC verdict per report", "approval request when QC fails (human-in-the-loop)"]
    criteria = ["100% of citations resolve to investigation sources", "100% of quoted excerpts verbatim in sources",
                "all URLs come from collected sources", "16 sections present", "findings carry epistemic labels"]
    depends_on = ["reporting"]

    def run(self, ctx: Context) -> AgentResult:
        verdicts = []
        with ctx.conn() as conn:
            for rep in rows(conn, "SELECT * FROM reports WHERE investigation_id=? AND qc_status='pending'", (ctx.investigation_id,)):
                text = Path(rep["markdown_path"]).read_text(encoding="utf-8")
                res = qc_report(conn, ctx.investigation_id, text, rep["language"])
                require = bool(ctx.params.get("require_publish_approval") or get_settings().kin_require_publish_approval)
                publish_now = bool(res["passed"]) and not require
                conn.execute("UPDATE reports SET qc_status=?, qc=?, published=? WHERE id=?",
                             ("passed" if res["passed"] else "failed", jdump(res), 1 if publish_now else 0, rep["id"]))
                verdicts.append({"report": rep["id"], "lang": rep["language"], **res})
                if not publish_now:
                    reason = ("Quality control failed; analyst review required before publication" if not res["passed"]
                              else "Analyst approval required before a passing report is published")
                    conn.execute("""INSERT INTO approvals (investigation_id, action, reason, detail, requested_at) VALUES (?,?,?,?,?)""",
                                 (ctx.investigation_id, "publish_report", reason,
                                  jdump({"report_id": rep["id"], "issues": res["issues"]}), utcnow()))
        passed = all(v["passed"] for v in verdicts)
        return AgentResult(("All reports passed QC" if passed else "QC failed — approval requested") +
                           f" ({sum(v['stats']['citations'] for v in verdicts)} citations, {sum(v['stats']['quotes_checked'] for v in verdicts)} excerpts verified).",
                           {"verdicts": verdicts, "passed": passed})

    def evaluate(self, ctx, result):
        return {"passed": result.metrics["passed"], "checks": [check("qc_passed", result.metrics["passed"])]}
