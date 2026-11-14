"""Timeline Intelligence Agent — dated event records with precision flags and trend shifts."""
from __future__ import annotations

from collections import defaultdict

from rapidfuzz import fuzz

from ..db import jdump
from ..nlp.dates import extract_event_date
from ..nlp.lexicon import is_hypothetical, match_relations
from .base import Agent, AgentResult, Context, add_finding, check, clear_findings, row
from .relationship import ACTOR_TYPES, sentence_mentions


class TimelineAgent(Agent):
    name = "timeline"
    title = "Timeline Intelligence Agent"
    responsibility = "Build chronological event records and identify significant changes and sequences."
    inputs = ["entity_mentions", "sources.published_at"]
    outputs = ["events (date, precision, type, cooperation score, source)", "daily cooperation/conflict trend & shift points"]
    criteria = ["every event cites a source sentence", "date precision recorded (day vs publication proxy)", "duplicates merged with also_reported_by"]
    depends_on = ["verification"]

    def run(self, ctx: Context) -> AgentResult:
        with ctx.conn() as conn:
            conn.execute("DELETE FROM events WHERE investigation_id=?", (ctx.investigation_id,))
            clear_findings(conn, ctx.investigation_id, self.name)
            srcs = {s["id"]: s for s in ctx.sources(conn)}
            events = []
            for (sid, sent), ments in sentence_mentions(conn, ctx.investigation_id).items():
                actors = [m for m in ments if m["type"] in ACTOR_TYPES]
                hits = match_relations(sent)
                if not actors or not hits:
                    continue
                rtype, score, pos = min(hits, key=lambda h: h[2])
                if score < 0 and rtype != "THREATENED" and is_hypothetical(sent, pos):
                    rtype, score = f"POTENTIAL_{rtype}", score / 2  # planned/conditional, not occurred
                date, prec = extract_event_date(sent, srcs[sid]["published_at"])
                events.append({"date": date, "prec": prec, "type": rtype, "score": score, "desc": sent, "sid": sid,
                               "ents": sorted({m["entity_id"] for m in actors}), "also": []})
            merged = []
            for e in sorted(events, key=lambda x: (x["date"] or "", x["sid"])):
                dup = next((m for m in merged if m["date"] == e["date"] and m["type"] == e["type"]
                            and fuzz.token_set_ratio(m["desc"], e["desc"]) >= 80), None)
                if dup:
                    if e["sid"] != dup["sid"] and e["sid"] not in dup["also"]:
                        dup["also"].append(e["sid"])
                    continue
                merged.append(e)
            for e in merged:
                conn.execute("""INSERT INTO events (investigation_id, event_date, date_precision, event_type, description, source_id,
                    entity_ids, also_reported_by, cooperation_score) VALUES (?,?,?,?,?,?,?,?,?)""",
                             (ctx.investigation_id, e["date"], e["prec"], e["type"], e["desc"], e["sid"], jdump(e["ents"]), jdump(e["also"]), e["score"]))
            daily = defaultdict(list)
            for e in merged:
                if e["date"]:
                    daily[e["date"]].append(e["score"])
            series = [{"date": d, "events": len(v), "mean_cooperation": round(sum(v) / len(v), 2),
                       "conflict_events": sum(1 for x in v if x < 0)} for d, v in sorted(daily.items())]
            shifts = []
            for prev, cur in zip(series, series[1:]):
                delta = cur["mean_cooperation"] - prev["mean_cooperation"]
                if abs(delta) >= 3 and cur["events"] >= 2:
                    shifts.append({"from": prev["date"], "to": cur["date"], "delta": round(delta, 2),
                                   "direction": "toward cooperation" if delta > 0 else "toward conflict"})
            add_finding(conn, ctx.investigation_id, self.name, "trend", "Daily cooperation/conflict index",
                        {"series": series, "shifts": shifts, "method": "mean CAMEO/Goldstein-inspired lexicon score per day (−10 conflict … +10 cooperation)",
                         "caveat": "Reflects how events were reported in collected sources; biased by coverage volume and lexicon."},
                        "assessment", "low")
            exact = sum(1 for e in merged if e["prec"] == "day")
        return AgentResult(f"{len(merged)} events ({exact} with explicit/relative dates, {len(merged) - exact} publication-date proxies); {len(shifts)} trend shifts.",
                           {"events": len(merged), "dated_exact": exact, "shifts": shifts, "days": len(series)})

    def evaluate(self, ctx, result):
        with ctx.conn() as conn:
            noprec = row(conn, "SELECT COUNT(*) n FROM events WHERE investigation_id=? AND date_precision IS NULL", (ctx.investigation_id,))["n"]
        return {"passed": noprec == 0, "checks": [check("precision_recorded", noprec == 0)]}
