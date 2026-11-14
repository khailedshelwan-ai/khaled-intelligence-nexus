"""Entity Intelligence Agent — extracts and resolves entities with traceable mentions."""
from __future__ import annotations

from ..db import jdump, jload, row
from ..nlp.entities import entity_key, extract_mentions, resolve_document, spacy_available
from ..nlp.text import split_sentences
from .base import Agent, AgentResult, Context, check, rows

MAX_SENTENCES = 150


def upsert_entity(conn, m) -> int:
    key = entity_key(m.canonical)
    e = row(conn, "SELECT id, aliases FROM entities WHERE norm_key=?", (key,))
    if e:
        aliases = set(jload(e["aliases"], []))
        if m.surface not in aliases and m.surface != m.canonical:
            aliases.add(m.surface)
            conn.execute("UPDATE entities SET aliases=? WHERE id=?", (jdump(sorted(aliases)[:50]), e["id"]))
        return e["id"]
    cur = conn.execute(
        "INSERT INTO entities (canonical_name, norm_key, type, aliases, country_code, lat, lon, origin) VALUES (?,?,?,?,?,?,?,?)",
        (m.canonical, key, m.type, jdump([m.surface] if m.surface != m.canonical else []), m.iso, m.lat, m.lon,
         "gazetteer" if m.method == "gazetteer" else "extracted"))
    return cur.lastrowid


def document_sentences(src: dict) -> list[str]:
    body = split_sentences(src["content"])[:MAX_SENTENCES]
    title = (src.get("title") or "").strip()
    sents = [title] if len(title) > 15 and title not in src["content"][: len(title) + 200] else []
    seen, out = set(), []
    for x in sents + body:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


class EntityAgent(Agent):
    name = "entity"
    title = "Entity Intelligence Agent"
    responsibility = "Extract and resolve people, organisations, governments, locations and other entities (EN/AR)."
    inputs = ["investigation sources"]
    outputs = ["entities (canonical, type, aliases, coordinates)", "entity_mentions (surface, sentence, method, source)"]
    criteria = ["every mention sentence occurs verbatim in its source", "entities resolved to canonical forms", "extraction method recorded"]
    depends_on = ["research"]
    critical = True

    def run(self, ctx: Context) -> AgentResult:
        with ctx.conn() as conn:
            conn.execute("DELETE FROM entity_mentions WHERE investigation_id=?", (ctx.investigation_id,))
            n_m, methods = 0, {}
            for src in ctx.sources(conn):
                ments = []
                for sent in document_sentences(src):
                    for m in extract_mentions(sent):
                        ments.append((sent, m))
                resolved = resolve_document([m for _, m in ments])
                for (sent, _), m in zip(ments, resolved):
                    eid = upsert_entity(conn, m)
                    conn.execute("INSERT INTO entity_mentions (investigation_id, entity_id, source_id, surface, sentence, method) VALUES (?,?,?,?,?,?)",
                                 (ctx.investigation_id, eid, src["id"], m.surface, sent, m.method))
                    n_m += 1
                    methods[m.method.split("+")[0]] = methods.get(m.method.split("+")[0], 0) + 1
            top = rows(conn, """SELECT e.canonical_name, e.type, COUNT(*) n, COUNT(DISTINCT m.source_id) docs FROM entity_mentions m
                JOIN entities e ON e.id=m.entity_id WHERE m.investigation_id=? GROUP BY e.id ORDER BY docs DESC, n DESC LIMIT 15""",
                       (ctx.investigation_id,))
            n_e = row(conn, "SELECT COUNT(DISTINCT entity_id) n FROM entity_mentions WHERE investigation_id=?", (ctx.investigation_id,))["n"]
        return AgentResult(f"{n_e} entities from {n_m} mentions (methods: {methods}; spaCy={'on' if spacy_available() else 'off'}).",
                           {"entities": n_e, "mentions": n_m, "methods": methods, "top": top})

    def evaluate(self, ctx, result):
        with ctx.conn() as conn:
            bad = row(conn, """SELECT COUNT(*) n FROM entity_mentions m JOIN sources s ON s.id=m.source_id
                WHERE m.investigation_id=? AND instr(s.content, m.sentence)=0 AND instr(s.title, m.sentence)=0""", (ctx.investigation_id,))["n"]
        return {"passed": bad == 0 and result.metrics["entities"] > 0, "checks": [
            check("mentions_traceable", bad == 0, f"{bad} mentions not found verbatim in source"),
            check("entities_found", result.metrics["entities"] > 0, str(result.metrics["entities"]))]}
