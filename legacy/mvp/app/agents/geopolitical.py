"""Geopolitical Intelligence Agent — actors, dyadic interactions, escalation trend and
interests, separating evidence-derived observations from the static analytic baseline."""
from __future__ import annotations

from collections import defaultdict

from ..nlp.lexicon import SCORES
from .base import Agent, AgentResult, Context, add_finding, check, clear_findings, rows
from .baselines import BASELINES

STATE_TYPES = ("country", "armed_group", "intergovernmental", "military", "government_body")


class GeopoliticalAgent(Agent):
    name = "geopolitical"
    title = "Geopolitical Intelligence Agent"
    responsibility = "Analyse state/actor interests, dyadic cooperation-conflict, alliances, rivalries and escalation dynamics."
    inputs = ["entities & mentions", "relationships", "events", "claims", "analytic baseline"]
    outputs = ["actor profiles", "dyad interaction table", "escalation assessment"]
    criteria = ["every observed interaction cites evidence", "baseline interests clearly labelled as non-sourced background"]
    depends_on = ["relationship", "timeline"]

    def run(self, ctx: Context) -> AgentResult:
        inv = ctx.investigation_id
        with ctx.conn() as conn:
            clear_findings(conn, inv, self.name)
            actors = rows(conn, f"""SELECT e.id, e.canonical_name name, e.type, COUNT(*) mentions, COUNT(DISTINCT m.source_id) docs
                FROM entity_mentions m JOIN entities e ON e.id=m.entity_id WHERE m.investigation_id=? AND e.type IN ({','.join('?'*len(STATE_TYPES))})
                GROUP BY e.id ORDER BY docs DESC, mentions DESC LIMIT 12""", (inv, *STATE_TYPES))
            rels = rows(conn, """SELECT r.*, a.canonical_name an, b.canonical_name bn FROM relationships r JOIN entities a ON a.id=r.src_entity_id
                JOIN entities b ON b.id=r.dst_entity_id WHERE r.investigation_id=? AND r.rel_type!='CO_MENTIONED'""", (inv,))
            dyads = defaultdict(lambda: {"cooperative": 0, "conflictual": 0, "types": defaultdict(int), "evidence": [], "scores": []})
            for r in rels:
                key = tuple(sorted((r["an"], r["bn"])))
                d = dyads[key]
                base = r["rel_type"].replace("POTENTIAL_", "")
                sc = SCORES.get(base, 0) / (2 if r["rel_type"].startswith("POTENTIAL_") else 1)
                d["scores"].append(sc)
                d["cooperative" if sc > 0 else "conflictual"] += 1
                d["types"][f"{r['an']} {r['rel_type']} {r['bn']}"] += 1
                if len(d["evidence"]) < 4:
                    d["evidence"].append({"source_id": r["source_id"], "excerpt": r["excerpt"][:300]})
            dyad_list = sorted(({"actors": list(k), "interactions": len(v["scores"]), "cooperative": v["cooperative"], "conflictual": v["conflictual"],
                                 "mean_score": round(sum(v["scores"]) / len(v["scores"]), 2), "patterns": dict(v["types"]), "evidence": v["evidence"]}
                                for k, v in dyads.items()), key=lambda x: -x["interactions"])[:12]
            for d in dyad_list:
                add_finding(conn, inv, self.name, "dyad", " ↔ ".join(d["actors"]), d, "assessment",
                            "moderate" if d["interactions"] >= 4 else "low")
            for a in actors:
                partners = [d for d in dyad_list if a["name"] in d["actors"]]
                stmts = rows(conn, """SELECT c.claim_key, c.text, c.source_id FROM claims c WHERE c.investigation_id=? AND
                    (c.claimant LIKE ? OR c.text LIKE ?) LIMIT 4""", (inv, f"%{a['name']}%", f"%{a['name']} said%"))
                add_finding(conn, inv, self.name, "actor", a["name"], {
                    "type": a["type"], "mentions": a["mentions"], "documents": a["docs"],
                    "interactions": [{"with": [x for x in d["actors"] if x != a["name"]][0] if len(set(d["actors"])) > 1 else a["name"],
                                      "mean_score": d["mean_score"], "n": d["interactions"]} for d in partners[:6]],
                    "attributed_statements": stmts,
                    "baseline_interests": BASELINES.get(a["name"]),
                    "baseline_label": "Analytic baseline (static background, not derived from collected sources)" if a["name"] in BASELINES else None,
                }, "assessment", "low")
            trend = rows(conn, "SELECT payload FROM findings WHERE investigation_id=? AND agent='timeline' AND kind='trend'", (inv,))
            from ..db import jload

            series = jload(trend[0]["payload"], {}).get("series", []) if trend else []
            recent = series[-3:]
            prior = series[:-3]
            def avg(s):
                return round(sum(x["mean_cooperation"] * x["events"] for x in s) / max(1, sum(x["events"] for x in s)), 2) if s else None
            ra, pa = avg(recent), avg(prior)
            direction = "insufficient data"
            if ra is not None and pa is not None:
                direction = "escalating (more conflictual reporting)" if ra < pa - 1 else "de-escalating (more cooperative reporting)" if ra > pa + 1 else "broadly stable"
            add_finding(conn, inv, self.name, "escalation", "Escalation assessment", {
                "recent_mean": ra, "prior_mean": pa, "direction": direction, "recent_days": [x["date"] for x in recent],
                "basis": "Weighted mean event cooperation score, last 3 dated days vs earlier days in collected sources."},
                "assessment", "low")
        return AgentResult(f"{len(actors)} key actors profiled, {len(dyad_list)} dyads; escalation trend: {direction}.",
                           {"actors": len(actors), "dyads": len(dyad_list), "trend": direction})

    def evaluate(self, ctx, result):
        return {"passed": True, "checks": [check("actors_profiled", result.metrics["actors"] > 0, str(result.metrics["actors"]))]}
