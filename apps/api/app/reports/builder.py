"""Intelligence Reporting engine: assembles a 16-section report (EN/AR) strictly from
persisted investigation data and renders Markdown, HTML (RTL for Arabic), DOCX and PDF."""
from __future__ import annotations

import html
import re
import shutil
import subprocess
import time
from pathlib import Path

import markdown as md

from ..db import jload, row, rows, utcnow
from ..llm.adapter import llm_status
from ..nlp.entities import spacy_available
from .i18n import LABELS, LIKELIHOOD_AR, SECTIONS, T

H_AR = {
    "H1": "تصعيد: تشتد المواجهة بين {a} و{b} خلال {h} يوماً (عمل عسكري مباشر جديد أو خطوات قسرية كبيرة).",
    "H2": "خفض مُدار للتصعيد: تؤدي الدبلوماسية أو الوساطة أو ضبط النفس إلى تراجع ملموس في الأعمال العدائية بين {a} و{b} خلال {h} يوماً.",
    "H3": "استمرار الوضع القائم المحسوب: استمرار الرسائل والإجراءات المحدودة/غير المباشرة دون تصعيد كبير أو تسوية خلال {h} يوماً.",
}
IND_AR = {
    "H1": ["ضربات مباشرة جديدة أو هجمات معلنة بين الأطراف الرئيسية", "إعلان نشر قوات أو تحركات حاملات طائرات", "تهديدات صريحة بالرد مع مهل زمنية", "حوادث تعطيل للملاحة في هرمز/البحر الأحمر"],
    "H2": ["الإعلان عن محادثات أو جولات وساطة أو زيارات مبعوثين", "استجابة لدعوات دول المنطقة إلى ضبط النفس", "إعلان وقف إطلاق نار أو هدنة أو تعليق للضربات", "إعفاءات من العقوبات أو تبادل سجناء"],
    "H3": ["استمرار التهديدات الخطابية دون متابعة عسكرية", "إجراءات محدودة أو بالوكالة دون عتبة التصعيد", "اقتراح محادثات دون انعقادها", "استقرار أسعار الطاقة وأقساط تأمين الشحن"],
}
INVAL_AR = {"H1": "وقف إطلاق نار مؤكد أو انعقاد محادثات أو غياب الهجمات لأسبوعين.", "H2": "ضربات مباشرة جديدة أو انهيار المحادثات أو رفض صريح للوساطة.",
            "H3": "تصعيد عسكري كبير أو اتفاق/وقف إطلاق نار رسمي."}
RISK_AR = {"Direct military escalation": "تصعيد عسكري مباشر", "Maritime / energy-flow disruption": "تعطّل الملاحة/تدفقات الطاقة",
           "Strikes on critical infrastructure": "استهداف البنية التحتية الحيوية", "Proxy / non-state spillover": "امتداد عبر الوكلاء/الفاعلين من غير الدول",
           "Nuclear crisis": "أزمة نووية", "Sanctions / economic coercion": "عقوبات/إكراه اقتصادي", "Humanitarian impact": "أثر إنساني"}
EXCERPT_MAX = 320


def q(text: str) -> str:
    """Verbatim evidence excerpt in curly quotes (QC verifies the quoted part is a substring of the source)."""
    t = (text or "").replace("“", '"').replace("”", '"').strip()
    if len(t) > EXCERPT_MAX:
        return f"“{t[:EXCERPT_MAX].rstrip()}” […]"
    return f"“{t}”"


def cite(ids) -> str:
    return " ".join(f"[S{i}]" for i in ids)


def md_escape_cell(s: str) -> str:
    return (s or "").replace("|", "/").replace("\n", " ")


def collect(conn, inv_id: int) -> dict:
    inv = row(conn, "SELECT * FROM investigations WHERE id=?", (inv_id,))
    srcs = rows(conn, """SELECT s.*, i.provenance, i.query found_by FROM sources s JOIN investigation_sources i ON i.source_id=s.id
                         WHERE i.investigation_id=? ORDER BY s.id""", (inv_id,))
    f = lambda kind: [dict(x, payload=jload(x["payload"], {})) for x in rows(conn, "SELECT * FROM findings WHERE investigation_id=? AND kind=? ORDER BY id", (inv_id, kind))]
    return {
        "inv": inv, "params": jload(inv["params"], {}), "plan": jload(inv["plan"], {}), "sources": srcs,
        "claims": rows(conn, "SELECT * FROM claims WHERE investigation_id=? ORDER BY independent_sources DESC, id", (inv_id,)),
        "evidence": rows(conn, """SELECT ce.*, c.claim_key FROM claim_evidence ce JOIN claims c ON c.id=ce.claim_id WHERE c.investigation_id=?""", (inv_id,)),
        "entities": rows(conn, """SELECT e.id, e.canonical_name, e.type, COUNT(*) mentions, COUNT(DISTINCT m.source_id) docs FROM entity_mentions m
                                  JOIN entities e ON e.id=m.entity_id WHERE m.investigation_id=? GROUP BY e.id ORDER BY docs DESC, mentions DESC LIMIT 25""", (inv_id,)),
        "relationships": rows(conn, """SELECT r.*, a.canonical_name an, b.canonical_name bn FROM relationships r JOIN entities a ON a.id=r.src_entity_id
                                       JOIN entities b ON b.id=r.dst_entity_id WHERE r.investigation_id=? ORDER BY (r.rel_type='CO_MENTIONED'), r.verification_status, r.id""", (inv_id,)),
        "events": rows(conn, "SELECT * FROM events WHERE investigation_id=? ORDER BY event_date, id", (inv_id,)),
        "hypotheses": f("hypothesis"), "scenarios": f("scenario"), "risks": f("risk"), "indicators": f("indicator"),
        "actors": f("actor"), "dyads": f("dyad"), "escalation": f("escalation"), "narratives": f("narrative"), "framing": f("framing"),
        "redteam": f("redteam"), "downgrades": f("downgrades"), "network": f("network"), "trend": f("trend"), "llm": f("llm_assessment"),
        "runs": rows(conn, "SELECT agent, status, summary, started_at, finished_at, evaluation FROM agent_runs WHERE investigation_id=? ORDER BY id", (inv_id,)),
    }


def build_markdown(d: dict, lang: str = "en") -> str:
    t, L, S = T[lang], LABELS[lang], SECTIONS[lang]
    ar = lang == "ar"
    inv, srcs, claims = d["inv"], d["sources"], d["claims"]
    by_id = {s["id"]: s for s in srcs}
    sup = {}
    for e in d["evidence"]:
        if e["stance"] == "supports":
            sup.setdefault(e["claim_key"], set()).add(e["source_id"])
    out = []
    w = out.append

    def lab(label, conf=None):
        return f"**[{L.get(label, label)}{' · ' + L[conf] if conf else ''}]**"

    def lik(x):
        return LIKELIHOOD_AR.get(x, x) if ar else x

    def claim_line(c):
        others = sorted(sup.get(c["claim_key"], set()) - {c["source_id"]})[:5]
        extra = f" ({t['also']} {cite(others)})" if others else ""
        return f"- {lab(c['epistemic_label'], c['confidence'])} {q(c['text'])} — [S{c['source_id']}]{extra} · {c['independent_sources']} {t['indep']} · `{c['claim_key']}`"

    dates = sorted(s["published_at"][:10] for s in srcs if s["published_at"])
    d0, d1 = (dates[0], dates[-1]) if dates else ("?", "?")
    new = sum(1 for s in srcs if s["provenance"] == "retrieved")
    origins = len({s["origin_group"] for s in srcs})
    facts = [c for c in claims if c["epistemic_label"] == "verified_fact"]
    reported = [c for c in claims if c["epistemic_label"] == "reported_claim"]
    contested = [c for c in claims if c["epistemic_label"] == "contested"]
    hyps = sorted(d["hypotheses"], key=lambda h: h["payload"].get("rank", 9))

    def hyp_text(h):
        p = h["payload"]
        if ar:
            a, b = (p.get("actors") or ["", ""])[:2]
            return H_AR[p["id"]].format(a=a, b=b, h=p.get("horizon_days"))
        return p["statement"]

    w(f"# {t['title']}: {inv['title']}")
    w("")
    w(f"*{t['classification']}*  ")
    w(f"**{t['query']}:** {inv['query']}  ")
    w(f"**{t['generated']}:** {utcnow()} · Investigation #{inv['id']}")
    w("")
    w(f"_{t['auto_note']}_")
    w("")
    # 1
    w(f"## 1. {S[0]}")
    w(t["scope"].format(n=len(srcs), new=new, kb=len(srcs) - new, orig=origins, d0=d0, d1=d1))
    w("")
    if facts:
        w(f"**{t['facts_head']}:**")
        for c in facts[:3]:
            w(claim_line(c))
    if hyps:
        h = hyps[0]
        w("")
        w(f"- {lab('assessment', 'low')} " + t["lead_hyp"].format(h=hyp_text(h), lik=lik(h["payload"]["likelihood"]), conf=L["low"]))
    if d["escalation"]:
        w(f"- {lab('assessment', 'low')} " + t["escalation"].format(d=d["escalation"][0]["payload"]["direction"]))
    hi = [r for r in d["redteam"] if r["payload"].get("severity") == "high"]
    if hi:
        w(f"- {lab('assessment')} " + t["rt"].format(c=f"{hi[0]['title']} — {hi[0]['payload']['detail']}"))
    w(f"- {len(facts)} {L['verified_fact']} · {len(reported)} {L['reported_claim']} · {len(contested)} {L['contested']}")
    if d["llm"]:
        w("")
        w(f"**{t['llm_head']}** ({d['llm'][0]['payload'].get('provider')}/{d['llm'][0]['payload'].get('model')}):")
        for line in d["llm"][0]["payload"].get("text", "").splitlines():
            if line.strip():
                w(f"- {line.strip()}")
    w("")
    # 2
    w(f"## 2. {S[1]}")
    w(f"### {t['facts_head']}")
    w("\n".join(claim_line(c) for c in facts[:12]) or t["none"])
    w(f"### {t['claims_head']}")
    w("\n".join(claim_line(c) for c in reported[:12]) or t["none"])
    w("")
    # 3
    w(f"## 3. {S[2]}")
    plan = d["plan"]
    for qq in plan.get("queries", []):
        w(f"- query `{qq['q']}` ({qq['lang']}, {qq['purpose']})")
    w(f"- collectors: {', '.join(plan.get('collectors', []))}; max sources {plan.get('max_sources')}")
    llm = llm_status()
    w(f"- NLP: gazetteer EN/AR + {'spaCy en_core_web_sm' if spacy_available() else 'heuristic NER'} + Arabic title heuristics; LLM: {llm['provider'] + '/' + llm['model'] if llm['active'] else 'inactive (rule-based mode)'}")
    w("- Reliability: Admiralty-style source grades A–F (editable table); official sources are authoritative for their own position only.")
    w("- Corroboration window: statements only corroborate/contradict each other if published within 2 days and their counted quantities agree.")
    w("- Independence: sources collapsed into origin groups (wire attribution, near-duplicate text, fuzzy titles); copies count once.")
    w("- Labels: VERIFIED FACT = ≥2 independent origins incl. grade A/B (or ≥3) and no contradiction; CONTESTED = contradicting material found; otherwise REPORTED CLAIM. For attributed statements, verification means the statement was made, not that it is true.")
    w("- Analytic outputs (hypotheses, risks, trends) are heuristic and capped at LOW confidence unless analyst-reviewed.")
    w("")
    # 4
    w(f"## 4. {S[3]}")
    grades = {}
    for s in srcs:
        grades[s["reliability"]] = grades.get(s["reliability"], 0) + 1
    w("| Grade | Sources |\n|---|---|\n" + "\n".join(f"| {g} | {n} |" for g, n in sorted(grades.items())))
    w("")
    w(f"### {t['contested_head']}")
    if contested:
        for c in contested[:10]:
            w(claim_line(c))
            for e in [e for e in d["evidence"] if e["claim_key"] == c["claim_key"] and e["stance"] == "contradicts"][:2]:
                w(f"    - ↯ [S{e['source_id']}] {q(e['excerpt'])} ({e['reason']})")
    else:
        w(t["none"])
    w("")
    # 5
    w(f"## 5. {S[4]}")
    w("| Entity | Type | Docs | Mentions |\n|---|---|---|---|")
    for e in d["entities"][:15]:
        w(f"| {md_escape_cell(e['canonical_name'])} | {e['type']} | {e['docs']} | {e['mentions']} |")
    w("")
    docrels = [r for r in d["relationships"] if r["rel_type"] != "CO_MENTIONED"][:15]
    for r in docrels:
        w(f"- {lab('reported_claim', r['confidence'])} **{r['an']} → {r['rel_type']} → {r['bn']}** ({r['verification_status']}, {r['event_date'] or t['unknown_date']}) — {q(r['excerpt'])} [S{r['source_id']}]")
    co = [r for r in d["relationships"] if r["rel_type"] == "CO_MENTIONED"][:8]
    if co:
        w("")
        w("_Co-occurrence links (not evidence of any relationship or affiliation):_ " + "; ".join(f"{r['an']} — {r['bn']}" for r in co))
    if d["network"]:
        n = d["network"][0]["payload"]
        w("")
        w(f"- {lab('assessment', 'low')} Network: {n['nodes']} nodes, {n['edges']} edges, {n['communities']} communities; most central: "
          + ", ".join(x["entity"] for x in n["top_degree"][:5]) + f". _{n['caveat']}_")
    w("")
    # 6
    w(f"## 6. {S[5]}")
    evs = d["events"]
    if len(evs) > 40:
        evs = sorted(evs, key=lambda e: (e["date_precision"] != "day", -abs(e["cooperation_score"])))[:40]
        evs.sort(key=lambda e: (e["event_date"] or "", e["id"]))
    for e in evs:
        also = jload(e["also_reported_by"], [])
        prox = f" {t['pub_proxy']}" if e["date_precision"] == "publication_proxy" else ""
        w(f"- **{e['event_date'] or t['unknown_date']}**{prox} · {e['event_type']} ({e['cooperation_score']:+g}) — {q(e['description'])} [S{e['source_id']}]"
          + (f" ({t['also']} {cite(also[:4])})" if also else ""))
    if not evs:
        w(t["none"])
    w("")
    # 7
    w(f"## 7. {S[6]}")
    for dy in d["dyads"][:8]:
        p = dy["payload"]
        ev = p["evidence"][0] if p["evidence"] else None
        w(f"- {lab('assessment', dy['confidence'])} **{' ↔ '.join(p['actors'])}**: {p['interactions']} interactions "
          f"({p['cooperative']} cooperative / {p['conflictual']} conflictual, mean {p['mean_score']:+g})"
          + (f" — e.g. {q(ev['excerpt'])} [S{ev['source_id']}]" if ev else ""))
    if d["trend"]:
        tr = d["trend"][0]["payload"]
        if tr.get("shifts"):
            w("- " + lab("assessment", "low") + " Trend shifts: " + "; ".join(f"{s['from']}→{s['to']} {s['direction']} ({s['delta']:+g})" for s in tr["shifts"][:5]))
    for nf in d["narratives"][:5]:
        p = nf["payload"]
        w(f"- {lab('assessment', 'low')} Narrative **{nf['title']}** — {len(p['source_ids'])} sources / {p['independent_origins']} origins, first seen: {p['first_seen']}, "
          f"span {p['span_hours']} h, frames {p['frames']} {cite(p['source_ids'][:6])}"
          + (f"; coordination indicators: {len(p['coordination_indicators'])}" if p["coordination_indicators"] else ""))
    if d["narratives"]:
        w(f"  - _{d['narratives'][0]['payload']['caveat']}_")
    if d["framing"]:
        for aff, v in d["framing"][0]["payload"]["by_affiliation"].items():
            w(f"- Framing — {aff} ({v['sources']} sources): {v['frames']}")
    w("")
    # 8
    w(f"## 8. {S[7]}")
    for a in d["actors"][:10]:
        p = a["payload"]
        w(f"### {a['title']}")
        w(f"- {t['observed']}: {p['documents']} documents, {p['mentions']} mentions; interactions: "
          + (", ".join(f"{x['with']} ({x['mean_score']:+g}, n={x['n']})" for x in p["interactions"]) or t["none"]))
        for s_ in p.get("attributed_statements", [])[:2]:
            w(f"  - {lab('reported_claim')} {q(s_['text'])} [S{s_['source_id']}]")
        if p.get("baseline_interests"):
            items = p["baseline_interests"]["ar" if ar else "en"]
            w(f"- _{t['baseline']}_: " + "; ".join(items))
    w("")
    # 9
    w(f"## 9. {S[8]}")
    w("| # | Hypothesis | Weighted inconsistency (ACH) | Likelihood | Confidence |\n|---|---|---|---|---|")
    for h in hyps:
        p = h["payload"]
        w(f"| {p['id']} | {md_escape_cell(hyp_text(h))} | {p['weighted_inconsistency']} | {lik(p['likelihood'])} | {L[h['confidence']]} |")
    for h in hyps:
        p = h["payload"]
        w(f"- **{p['id']}** {lab('hypothesis', h['confidence'])} consistent evidence: {', '.join(p['supporting_evidence'][:8]) or '—'}; inconsistent: {', '.join(p['inconsistent_evidence'][:8]) or '—'}")
    w("")
    # 10
    w(f"## 10. {S[9]}")
    gaps = []
    for r in d["redteam"]:
        if r["payload"]["severity"] in ("high", "medium") or r["title"].startswith("Perspective gap"):
            gaps.append(f"- {lab('unknown')} {r['title']}: {r['payload']['detail']} → {r['payload']['recommendation']}")
    qs = {}
    for c in claims:
        for qq in jload(c["outstanding_questions"], []):
            qs[qq.split(":")[0][:60]] = qs.get(qq.split(":")[0][:60], 0) + 1
    w("\n".join(gaps) or t["none"])
    w("")
    w("Outstanding questions across claims: " + "; ".join(f"{k} (×{v})" for k, v in sorted(qs.items(), key=lambda x: -x[1])[:6]))
    w("")
    # 11
    w(f"## 11. {S[10]}")
    if hyps:
        p = hyps[0]["payload"]
        w(f"- {lab('assessment', 'low')} " + t["lead_hyp"].format(h=hyp_text(hyps[0]), lik=lik(p["likelihood"]), conf=L["low"]))
        w(f"- {lab('assessment', 'low')} Alternatives remain plausible: " + "; ".join(f"{h['payload']['id']} ({lik(h['payload']['likelihood'])})" for h in hyps[1:]))
    for r in d["redteam"][:6]:
        w(f"- Red team [{r['payload']['severity']}]: {r['title']} — {r['payload']['detail']}")
    dg = d["downgrades"][0]["payload"]["items"] if d["downgrades"] else []
    if dg:
        w(f"- Red team downgraded {len(dg)} claims: " + "; ".join(f"{x['claim']} ({x['reason']})" for x in dg[:5]))
    w("")
    # 12
    w(f"## 12. {S[11]}")
    w("| Risk | Likelihood (1–5) | Impact (1–5) | Score | Evidence |\n|---|---|---|---|---|")
    for r in sorted(d["risks"], key=lambda x: -x["payload"]["risk_score"]):
        p = r["payload"]
        w(f"| {RISK_AR.get(r['title'], r['title']) if ar else r['title']} | {p['likelihood_1_5']} | {p['impact_1_5']} | {p['risk_score']} | {cite(p['evidence_source_ids'][:5])} |")
    if d["risks"]:
        w(f"\n_{d['risks'][0]['payload']['caveat']}_")
    w("")
    # 13
    w(f"## 13. {S[12]}")
    for s_ in d["scenarios"]:
        p = s_["payload"]
        hid = p["hypothesis"]
        hy = next((h for h in hyps if h["payload"]["id"] == hid), None)
        w(f"- **{hid}** {lab('hypothesis', 'low')} {hyp_text(hy) if hy else p['narrative']} — {lik(p['likelihood'])}; "
          f"invalidated by: {INVAL_AR[hid] if ar else p['invalidation_conditions']}")
    w("")
    # 14
    w(f"## 14. {S[13]}")
    for hid in ("H1", "H2", "H3"):
        inds = IND_AR[hid] if ar else [i["title"] for i in d["indicators"] if i["payload"]["hypothesis"] == hid]
        if inds:
            w(f"- **{hid}**: " + "; ".join(inds))
    w("")
    # 15
    w(f"## 15. {S[14]}")
    for h in hyps:
        p = h["payload"]
        w(f"- **{p['id']}** · horizon {p['horizon_days']}d · {lik(p['likelihood'])} · {L[h['confidence']]} · assumptions: {'; '.join(p['key_assumptions'])} · "
          f"invalidation: {INVAL_AR[p['id']] if ar else p['invalidation_conditions']}")
    w(f"- {lab('assessment', 'low')} Overall confidence is LOW: heuristic analytics over {len(srcs)} sources; analyst review required before operational use.")
    w("")
    # 16
    w(f"## 16. {S[15]}")
    for s in srcs:
        url = s["url"] or ""
        link = f"[{url}]({url})" if url.startswith(("http://", "https://")) else (url or "uploaded file")
        flags = ", ".join(jload(s["flags"], []))
        aff = jload(s["meta"], {}).get("state_affiliation")
        w(f"- **[S{s['id']}]** {s['publisher']} — {md_escape_cell(s['title'])}. {link} · {t['published']}: {s['published_at'] or t['unknown_date']} · "
          f"{t['retrieved']}: {s['retrieved_at']} · {t['grade']} {s['reliability']} ({s['source_type']}{', ' + aff if aff else ''}) · {t['origin']}: {s['origin_group']} · "
          f"{t['prov_retrieved'] if s['provenance'] == 'retrieved' else t['prov_kb']}{' · ' + flags if flags else ''}")
    w("")
    w("### Appendix A — Agent execution trace")
    for r in d["runs"]:
        ev = jload(r["evaluation"], {})
        w(f"- `{r['agent']}` {r['status']} ({r['started_at']} → {r['finished_at']}) — {r['summary'] or ''} · self-evaluation: {'pass' if ev.get('passed') else 'FAIL' if ev else 'n/a'}")
    return "\n".join(out) + "\n"


CSS = """body{font-family:'Noto Naskh Arabic','Segoe UI',Tahoma,Arial,sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;line-height:1.55;color:#111}
h1{border-bottom:3px solid #0b3d91}h2{color:#0b3d91;border-bottom:1px solid #ccd;margin-top:2rem}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccd;padding:4px 8px}
p,li,td{unicode-bidi:plaintext}code{background:#eef;padding:0 3px}strong{color:#0b2a5b}"""


def to_html(markdown_text: str, lang: str, title: str) -> str:
    safe = markdown_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # neutralise any HTML in source text
    body = md.markdown(safe, extensions=["tables"])
    body = re.sub(r'href="(?!https?://)[^"]*"', 'href="#"', body)
    d = "rtl" if lang == "ar" else "ltr"
    return f'<!doctype html><html lang="{lang}" dir="{d}"><head><meta charset="utf-8"><title>{html.escape(title)}</title><style>{CSS}</style></head><body>{body}</body></html>'


def to_docx(markdown_text: str, lang: str, path: Path) -> None:
    import docx
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    doc = docx.Document()
    rtl = lang == "ar"

    def para(p):
        if rtl:
            pPr = p._p.get_or_add_pPr()
            b = OxmlElement("w:bidi")
            b.set(qn("w:val"), "1")
            pPr.append(b)
        return p

    for line in markdown_text.splitlines():
        s = line.rstrip()
        if not s or set(s) <= {"|", "-", " "}:
            continue
        clean = re.sub(r"\*\*|`|_(?=\S)|(?<=\S)_", "", s)
        if s.startswith("# "):
            para(doc.add_heading(clean[2:], 0))
        elif s.startswith("## "):
            para(doc.add_heading(clean[3:], 1))
        elif s.startswith("### "):
            para(doc.add_heading(clean[4:], 2))
        elif s.lstrip().startswith("- "):
            para(doc.add_paragraph(clean.lstrip()[2:], style="List Bullet"))
        else:
            para(doc.add_paragraph(clean.strip("| ").replace(" | ", "  ·  ")))
    doc.save(str(path))


def find_chrome() -> str | None:
    for c in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(c)
        if p:
            return p
    return None


def to_pdf(html_path: Path, pdf_path: Path) -> bool:
    """Render PDF with headless Chrome. Some environments write the file and then do not exit,
    so the process is stopped once a non-trivial PDF is on disk."""
    chrome = find_chrome()
    if not chrome:
        return False
    try:
        proc = subprocess.Popen(
            [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--no-pdf-header-footer",
             f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 20
        while time.time() < deadline:
            if pdf_path.exists() and pdf_path.stat().st_size > 1000:
                time.sleep(0.2)
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                return True
            if proc.poll() is not None:
                break
            time.sleep(0.2)
        if proc.poll() is None:
            proc.kill()
        return pdf_path.exists() and pdf_path.stat().st_size > 1000
    except Exception:
        return False


def render(conn, inv_id: int, lang: str, out_dir: Path, pdf: bool = True) -> dict:
    d = collect(conn, inv_id)
    text = build_markdown(d, lang)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"report_inv{inv_id}_{lang}"
    mp, hp, dp, pp = (out_dir / f"{stem}.{x}" for x in ("md", "html", "docx", "pdf"))
    mp.write_text(text, encoding="utf-8")
    hp.write_text(to_html(text, lang, d["inv"]["title"]), encoding="utf-8")
    to_docx(text, lang, dp)
    has_pdf = to_pdf(hp, pp) if pdf else False
    return {"markdown": text, "markdown_path": str(mp), "html_path": str(hp), "docx_path": str(dp), "pdf_path": str(pp) if has_pdf else None, "data": d}
