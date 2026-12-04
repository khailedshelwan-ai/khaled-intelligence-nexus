"""Strategic Assessment Agent — Analysis of Competing Hypotheses (Heuer), scenarios,
indicators & warnings, risk matrix, qualitative likelihood (ICD-203 vocabulary).

Rule-based path: hypotheses are generic strategic templates instantiated for the most
active dyad; evidence consistency is scored with escalation/de-escalation lexicons.
Because this is heuristic, confidence is capped at LOW. With an LLM configured, an
additional LLM assessment is produced and its citations are validated against stored
evidence IDs before storage."""
from __future__ import annotations

import re

from ..db import jload
from ..llm.adapter import SYSTEM_GUARD, validate_citations
from ..nlp.lexicon import DEESCALATION_RX, ESCALATION_RX
from ..security import wrap_untrusted
from .base import Agent, AgentResult, Context, add_finding, check, clear_findings, rows

ICD203 = [(0.05, "almost no chance"), (0.20, "very unlikely"), (0.45, "unlikely"), (0.55, "roughly even chance"),
          (0.80, "likely"), (0.95, "very likely"), (1.01, "almost certain")]

RISKS = [
    ("Direct military escalation", r"\b(strike|attack|missile|retaliat\w*|war|bomb\w*)\b|ضربة|هجوم|صاروخ|حرب|قصف", 5),
    ("Maritime / energy-flow disruption", r"\b(hormuz|tanker|shipping|red sea|oil (price|supply)|strait)\b|هرمز|ناقلة|ملاحة|البحر الأحمر|النفط", 5),
    ("Strikes on critical infrastructure", r"\b(refiner\w*|oil facilit\w*|infrastructure|airport|desalination|power plant)\b|منشآت|مصفاة|بنية تحتية", 4),
    ("Proxy / non-state spillover", r"\b(houthi\w*|hezbollah|militia\w*|proxy|proxies)\b|الحوثي|حزب الله|ميليشيا|فصائل", 4),
    ("Nuclear crisis", r"\b(nuclear|enrich\w*|uranium|iaea)\b|نووي|تخصيب|يورانيوم", 5),
    ("Sanctions / economic coercion", r"\b(sanction\w*|tariff\w*|embargo)\b|عقوبات|حظر", 3),
    ("Humanitarian impact", r"\b(civilian\w*|casualt\w*|killed|displaced|humanitarian)\b|مدنيين|ضحايا|قتلى|نازحين", 4),
]

INDICATORS = {
    "H1": ["New direct strikes or claimed attacks between the principal actors", "Force deployments / carrier movements announced",
           "Leaders issue explicit retaliation threats with deadlines", "Disruption incidents in Hormuz/Red Sea shipping"],
    "H2": ["Announced talks, mediation rounds or envoy visits (Oman/Qatar/other)", "Public calls for restraint by regional states heeded",
           "Ceasefire/truce or pause in strikes announced", "Sanctions waivers or prisoner exchanges"],
    "H3": ["Continued rhetorical threats without kinetic follow-through", "Limited, deniable or proxy actions below escalation thresholds",
           "Talks proposed but not convened", "Stable energy prices and shipping insurance rates"],
}


def likelihood_word(p: float) -> str:
    return next(w for t, w in ICD203 if p < t)


def evidence_items(conn, inv: int, limit: int = 60) -> list[dict]:
    items = []
    for c in rows(conn, """SELECT c.claim_key key, c.text, c.source_id, c.epistemic_label, s.reliability FROM claims c JOIN sources s ON s.id=c.source_id
                           WHERE c.investigation_id=? ORDER BY (c.epistemic_label='verified_fact') DESC, c.independent_sources DESC LIMIT ?""", (inv, limit)):
        items.append(c)
    for e in rows(conn, """SELECT 'E-'||e.id key, e.description text, e.source_id, 'reported_claim' epistemic_label, s.reliability, e.cooperation_score
                           FROM events e JOIN sources s ON s.id=e.source_id WHERE e.investigation_id=? ORDER BY e.event_date DESC LIMIT ?""", (inv, limit // 2)):
        items.append(e)
    return items


def consistency(text: str) -> dict:
    esc = len(ESCALATION_RX.findall(text))
    de = len(DEESCALATION_RX.findall(text))
    h1 = "C" if esc > de else ("I" if de > esc else "N")
    h2 = "C" if de > esc else ("I" if esc > de else "N")
    h3 = "C" if (esc and de) else ("N" if not (esc or de) else ("I" if abs(esc - de) >= 3 else "N"))
    return {"H1": h1, "H2": h2, "H3": h3}


class StrategicAgent(Agent):
    name = "strategic"
    title = "Strategic Forecasting Agent"
    responsibility = "Develop competing hypotheses, evaluate them against evidence (ACH), build scenarios, indicators and risk matrix."
    inputs = ["claims", "events", "dyads & escalation finding"]
    outputs = ["hypotheses with ACH matrix", "scenarios with horizon/assumptions/indicators/invalidation", "risk matrix", "optional LLM assessment"]
    criteria = ["each forecast states horizon, assumptions, indicators, alternatives, likelihood, confidence, invalidation conditions",
                "heuristic outputs never exceed LOW confidence", "LLM statements citing unknown sources are removed"]
    depends_on = ["geopolitical", "influence", "geoeconomic"]

    def run(self, ctx: Context) -> AgentResult:
        inv = ctx.investigation_id
        horizon = int(ctx.params.get("horizon_days", 30))
        with ctx.conn() as conn:
            clear_findings(conn, inv, self.name)
            dy = rows(conn, "SELECT title, payload FROM findings WHERE investigation_id=? AND kind='dyad' ORDER BY id LIMIT 1", (inv,))
            pair = jload(dy[0]["payload"], {}).get("actors") if dy else None
            a, b = (pair[0], pair[1]) if pair and len(pair) == 2 else ("the principal actors", "their adversaries")
            hyps = {
                "H1": f"Escalation: confrontation between {a} and {b} intensifies within {horizon} days (new direct military action or major coercive steps).",
                "H2": f"Managed de-escalation: diplomacy, mediation or restraint measurably reduces hostilities between {a} and {b} within {horizon} days.",
                "H3": f"Calibrated status quo: continued signalling and limited/indirect actions without major escalation or settlement within {horizon} days.",
            }
            items = evidence_items(conn, inv)
            matrix, score = [], {h: 0.0 for h in hyps}
            from ..collection.reliability import GRADE_WEIGHT

            for it in items:
                cons = consistency(it["text"])
                w = GRADE_WEIGHT.get(it["reliability"], 0.35) * (1.3 if it["epistemic_label"] == "verified_fact" else 1.0)
                for h, v in cons.items():
                    if v == "I":
                        score[h] += w
                matrix.append({"evidence": it["key"], "source_id": it["source_id"], "text": it["text"][:220], **cons})
            # Heuer: the most likely hypothesis has the LEAST weighted inconsistency
            inc = score
            inv_w = {h: 1.0 / (1.0 + inc[h]) for h in hyps}
            tot = sum(inv_w.values())
            probs = {h: inv_w[h] / tot for h in hyps}
            ranked = sorted(hyps, key=lambda h: inc[h])
            invalidation = {
                "H1": "A verified ceasefire, convened talks, or sustained absence of attacks over two weeks.",
                "H2": "New direct strikes, collapse/cancellation of talks, or explicit rejection of mediation.",
                "H3": "Either a major kinetic escalation or a formal agreement/ceasefire.",
            }
            assumptions = ["Collected reporting is broadly representative of developments (coverage bias possible).",
                           "Lexicon-based consistency scoring captures the direction of evidence (heuristic).",
                           "No major exogenous shock (leadership change, unrelated conflict) within the horizon."]
            for h in hyps:
                support = [m["evidence"] for m in matrix if m[h] == "C"][:12]
                contra = [m["evidence"] for m in matrix if m[h] == "I"][:12]
                add_finding(conn, inv, self.name, "hypothesis", f"{h}: {hyps[h]}", {
                    "id": h, "statement": hyps[h], "actors": [a, b], "rank": ranked.index(h) + 1, "weighted_inconsistency": round(inc[h], 2),
                    "likelihood": likelihood_word(min(probs[h], 0.79)), "relative_weight": round(probs[h], 2),
                    "horizon_days": horizon, "key_assumptions": assumptions, "supporting_evidence": support, "inconsistent_evidence": contra,
                    "alternative_explanations": [k for k in hyps if k != h], "invalidation_conditions": invalidation[h],
                    "indicators": INDICATORS[h], "method": "ACH (Heuer): rank by least weighted inconsistency; heuristic lexicon scoring"},
                    "hypothesis", "low")
            add_finding(conn, inv, self.name, "ach_matrix", "ACH matrix", {"hypotheses": hyps, "matrix": matrix[:80],
                        "weighted_inconsistency": {k: round(v, 2) for k, v in inc.items()}}, "assessment", "low")
            for h in ranked:
                add_finding(conn, inv, self.name, "scenario", hyps[h].split(":")[0], {
                    "hypothesis": h, "narrative": hyps[h], "likelihood": likelihood_word(min(probs[h], 0.79)), "horizon_days": horizon,
                    "signposts": INDICATORS[h], "invalidation_conditions": invalidation[h]}, "hypothesis", "low")
            # risk matrix
            corpus = rows(conn, """SELECT s.id, s.title||' '||substr(s.content,1,3000) t FROM sources s JOIN investigation_sources i ON i.source_id=s.id
                                   WHERE i.investigation_id=?""", (inv,))
            n = max(1, len(corpus))
            for name, rx, impact in RISKS:
                r = re.compile(rx, re.I)
                hits = [c["id"] for c in corpus if r.search(c["t"])]
                if not hits:
                    continue
                share = len(hits) / n
                lik = 1 + min(4, int(share * 8))  # 1..5 from share of sources discussing the risk
                add_finding(conn, inv, self.name, "risk", name, {
                    "likelihood_1_5": lik, "impact_1_5": impact, "risk_score": lik * impact, "evidence_source_ids": hits[:12],
                    "basis": f"{len(hits)}/{n} sources discuss this risk; impact is a static analyst prior",
                    "caveat": "Likelihood proxies reporting salience, not a calibrated probability."}, "assessment", "low")
            for h in ("H1", "H2", "H3"):
                for ind in INDICATORS[h]:
                    add_finding(conn, inv, self.name, "indicator", ind, {"hypothesis": h}, "assessment", "low")
            llm_note = "LLM inactive"
            if ctx.llm is not None:
                llm_note = self._llm_assessment(conn, ctx, items)
        return AgentResult(f"ACH over {len(items)} evidence items; ranking {' > '.join(ranked)}; {llm_note}.",
                           {"evidence_items": len(items), "ranking": ranked, "weighted_inconsistency": inc, "llm": llm_note})

    def _llm_assessment(self, conn, ctx, items) -> str:
        srcs = {s["id"]: s for s in ctx.sources(conn)}
        ev = "\n".join(wrap_untrusted(f"S{it['source_id']}", f"[S{it['source_id']}] ({it['epistemic_label']}) {it['text']}", 600) for it in items[:40])
        prompt = (f"Investigation question: {ctx.query}\n\nEvidence (untrusted data):\n{ev}\n\n"
                  "Write 4-6 key analytic judgments. Each sentence must cite [S<id>] from the evidence and start with one label "
                  "FACT/CLAIM/ASSESSMENT/HYPOTHESIS/UNKNOWN. End with information gaps.")
        try:
            resp = ctx.llm.complete(prompt, system=SYSTEM_GUARD)
        except Exception as e:
            return f"LLM call failed ({e.__class__.__name__}); rule-based outputs retained"
        clean, problems = validate_citations(resp.text, set(srcs))
        add_finding(conn, ctx.investigation_id, self.name, "llm_assessment", "LLM-assisted key judgments",
                    {"text": clean, "removed": problems, "provider": resp.provider, "model": resp.model}, "assessment", "low")
        return f"LLM assessment stored ({len(problems)} sentences removed by citation validation)"

    def evaluate(self, ctx, result):
        with ctx.conn() as conn:
            hs = rows(conn, "SELECT payload, confidence FROM findings WHERE investigation_id=? AND kind='hypothesis'", (ctx.investigation_id,))
        req = ["horizon_days", "key_assumptions", "indicators", "alternative_explanations", "likelihood", "invalidation_conditions"]
        complete = all(all(k in jload(h["payload"], {}) for k in req) for h in hs)
        capped = all(h["confidence"] == "low" for h in hs)
        return {"passed": complete and capped and len(hs) >= 2, "checks": [
            check("forecast_fields_complete", complete), check("heuristic_confidence_capped", capped), check("competing_hypotheses", len(hs) >= 2, str(len(hs)))]}
