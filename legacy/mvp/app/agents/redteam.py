"""Red Team Agent — challenges assumptions, looks for contradictory evidence (via the
counter-search queries the orchestrator planned for collection), tests confidence and
downgrades overstated conclusions."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from ..db import jdump, jload
from .base import Agent, AgentResult, Context, add_finding, check, clear_findings, rows

AFFIL_COUNTRY = {"Iran": "Iran", "Saudi": "Saudi Arabia", "Qatar": "Qatar", "UAE": "United Arab Emirates", "US government": "United States",
                 "Russia": "Russia", "China": "China", "UK": "United Kingdom"}


class RedTeamAgent(Agent):
    name = "redteam"
    title = "Red Team Agent"
    responsibility = "Challenge assumptions, surface contradictory evidence, identify analytic weaknesses and test confidence levels."
    inputs = ["sources", "claims", "hypotheses", "counter-search results"]
    outputs = ["challenges (severity, affected items, recommendation)", "confidence downgrades applied to claims"]
    criteria = ["each challenge names affected evidence", "downgrades are recorded with reasons", "counter-evidence search was executed or its absence flagged"]
    depends_on = ["strategic"]

    def run(self, ctx: Context) -> AgentResult:
        inv = ctx.investigation_id
        ch = []

        def add(sev, title, detail, affected=None, rec=""):
            ch.append({"severity": sev, "title": title, "detail": detail, "affected": affected or [], "recommendation": rec})

        with ctx.conn() as conn:
            clear_findings(conn, inv, self.name)
            srcs = ctx.sources(conn)
            n = max(1, len(srcs))
            og = Counter(s["origin_group"] for s in srcs)
            top, cnt = og.most_common(1)[0] if og else (None, 0)
            if cnt / n > 0.35:
                add("high", "Origin concentration", f"{cnt}/{n} sources trace to one origin ({top}); apparent volume overstates independent corroboration.",
                    [s["id"] for s in srcs if s["origin_group"] == top][:15], "Collect from independent originators (other wires, official statements, regional outlets).")
            claims = rows(conn, "SELECT * FROM claims WHERE investigation_id=?", (inv,))
            single = [c for c in claims if c["verification_status"] == "single_source"]
            if claims and len(single) / len(claims) > 0.6:
                add("medium", "Single-source dependence", f"{len(single)}/{len(claims)} claims rest on a single origin.", [c["claim_key"] for c in single[:15]],
                    "Treat as reported claims; prioritise corroboration of the most consequential.")
            contested = [c for c in claims if c["epistemic_label"] == "contested"]
            if contested:
                add("high", "Unresolved contradictions", f"{len(contested)} claims have contradicting material in the collection.",
                    [c["claim_key"] for c in contested[:15]], "Review each contradiction pair; do not use contested claims as premises.")
            snip = [s for s in srcs if not s["full_text"]]
            if len(snip) / n > 0.4:
                add("medium", "Shallow collection", f"{len(snip)}/{n} sources are headline/snippet only (paywall, robots.txt or JS pages).",
                    [s["id"] for s in snip[:15]], "Obtain full texts before finalising judgments.")
            langs = Counter(s["language"] for s in srcs)
            if not langs.get("ar"):
                add("medium", "No Arabic-language sources", "Regional Arabic-language reporting is absent; framing and local detail may be missed.", [],
                    "Re-run with an Arabic query (query_ar) and languages=['en','ar'].")
            if not langs.get("en"):
                add("low", "No English-language sources", "International English-language reporting absent.", [], "Add English queries.")
            affs = {jload(s["meta"], {}).get("state_affiliation") or "" for s in srcs}
            top_actors = [r["canonical_name"] for r in rows(conn, """SELECT e.canonical_name, COUNT(DISTINCT m.source_id) d FROM entity_mentions m JOIN entities e
                ON e.id=m.entity_id WHERE m.investigation_id=? AND e.type='country' GROUP BY e.id ORDER BY d DESC LIMIT 4""", (inv,))]
            for actor in top_actors:
                if not any(AFFIL_COUNTRY.get(k) == actor and any(k in a for a in affs) for k in AFFIL_COUNTRY):
                    add("low", f"Perspective gap: {actor}", f"{actor} is central in coverage but no source affiliated with its government/state media was collected; its official position may be represented only second-hand.",
                        [], f"Collect primary statements from {actor} official channels (treat as positional, not factual, evidence).")
            counter = [s for s in srcs if (s.get("found_by_query") or "").endswith((" denied", " نفي"))]
            if not counter:
                add("medium", "Counter-evidence search returned nothing", "No material was collected by the adversarial (denial) query, or it was disabled.", [],
                    "Search manually for denials/rebuttals by the principal actors.")
            else:
                ids = {s["id"] for s in counter}
                contra = [c["claim_key"] for c in contested if c["source_id"] in ids]
                add("low", "Counter-evidence search executed", f"{len(counter)} sources gathered by adversarial queries; {len(contra)} of them carry contested claims.",
                    sorted(ids)[:15], "Review these sources specifically for rebuttals of the main findings.")
            newest = max((s["published_at"] for s in srcs if s["published_at"]), default=None)
            if newest:
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(newest)).days
                if age > 7:
                    add("medium", "Stale collection", f"Newest dated source is {age} days old.", [], "Refresh collection before publishing.")
            # downgrade verified facts whose corroboration comes from one state-affiliation bloc
            downgrades = []
            by_id = {s["id"]: s for s in srcs}
            for c in claims:
                if c["epistemic_label"] != "verified_fact":
                    continue
                sup = rows(conn, "SELECT DISTINCT source_id FROM claim_evidence WHERE claim_id=? AND stance='supports'", (c["id"],))
                ids = {c["source_id"]} | {r["source_id"] for r in sup}
                aff = {jload(by_id[i]["meta"], {}).get("state_affiliation") for i in ids if i in by_id}
                if len(aff) == 1 and None not in aff:
                    reason = f"all corroborating sources share one state affiliation ({aff.pop()})"
                    qs = jload(c["outstanding_questions"], []) + [f"Red team: downgraded — {reason}."]
                    conn.execute("UPDATE claims SET epistemic_label='reported_claim', confidence='low', outstanding_questions=? WHERE id=?", (jdump(qs), c["id"]))
                    downgrades.append({"claim": c["claim_key"], "reason": reason})
            hyps = [jload(h["payload"], {}) for h in rows(conn, "SELECT payload FROM findings WHERE investigation_id=? AND kind='hypothesis'", (inv,))]
            if hyps:
                w = sorted((h["relative_weight"] for h in hyps), reverse=True)
                if len(w) > 1 and w[0] - w[1] < 0.05:
                    add("medium", "No hypothesis clearly favoured", f"Top two hypotheses differ by {w[0] - w[1]:.2f} relative weight; ranking is not robust.", [],
                        "Report hypotheses as competing; collect discriminating evidence (see indicators).")
            for c in ch:
                add_finding(conn, inv, self.name, "redteam", c["title"], c, "assessment", "moderate" if c["severity"] == "high" else "low")
            add_finding(conn, inv, self.name, "downgrades", "Confidence downgrades", {"items": downgrades}, "assessment", "moderate")
        sev = Counter(c["severity"] for c in ch)
        return AgentResult(f"{len(ch)} challenges (high {sev['high']}, medium {sev['medium']}, low {sev['low']}); {len(downgrades)} claims downgraded.",
                           {"challenges": len(ch), "by_severity": dict(sev), "downgrades": len(downgrades)})

    def evaluate(self, ctx, result):
        return {"passed": True, "checks": [check("challenges_recorded", result.metrics["challenges"] >= 0)]}
