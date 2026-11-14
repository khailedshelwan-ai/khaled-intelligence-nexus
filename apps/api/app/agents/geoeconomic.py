"""Geoeconomic agent.

Scans stored sources for economic signals (energy, sanctions, prices, shipping).
Correlation between an economic series and a political event is reported as co-occurrence
only. It is never treated as evidence of coordination, attribution, or intent.
"""
from __future__ import annotations

import re

from .base import Agent, AgentResult, Context, add_finding, check, clear_findings

ECON = re.compile(
    r"\b(oil|crude|opec|brent|sanctions?|gdp|inflation|shipping|tanker|lng|embargo|tariff)\b|"
    r"نفط|عقوبات|تضخم|ناقلة|غاز",
    re.I,
)
CAVEAT = ("Economic and political items that appear in the same corpus are co-occurring reports. "
          "That correlation is not evidence of coordination, attribution, or intent.")


class GeoeconomicAgent(Agent):
    name = "geoeconomic"
    title = "Geoeconomic Agent"
    responsibility = "Surface economic and energy signals present in collected sources, labelled as reporting salience."
    inputs = ["sources"]
    outputs = ["geoeconomic finding with source ids and an explicit non-attribution caveat"]
    criteria = ["finding cites stored source ids only", "caveat forbids inferring intent from correlation"]
    depends_on = ["verification"]

    def run(self, ctx: Context) -> AgentResult:
        with ctx.conn() as conn:
            clear_findings(conn, ctx.investigation_id, self.name)
            srcs = ctx.sources(conn)
            hits = []
            for s in srcs:
                blob = f"{s.get('title') or ''}\n{(s.get('content') or '')[:4000]}"
                if ECON.search(blob):
                    hits.append({"source_id": s["id"], "publisher": s.get("publisher"), "title": s.get("title")})
            add_finding(conn, ctx.investigation_id, self.name, "geoeconomic", "Geoeconomic signals in collected reporting", {
                "source_ids": [h["source_id"] for h in hits[:24]],
                "examples": hits[:8],
                "count": len(hits),
                "method": "lexicon over stored source text",
                "caveat": CAVEAT,
                "correlation_is_not_attribution": True,
            }, "assessment", "low")
        return AgentResult(f"{len(hits)} sources mention economic or energy terms. {CAVEAT}", {"hits": len(hits)})

    def evaluate(self, ctx, result):
        with ctx.conn() as conn:
            from .base import row
            f = row(conn, "SELECT payload FROM findings WHERE investigation_id=? AND agent='geoeconomic'", (ctx.investigation_id,))
        ok = bool(f) and "not evidence of coordination" in (f["payload"] or "")
        return {"passed": ok, "checks": [check("non_attribution_caveat", ok)]}
