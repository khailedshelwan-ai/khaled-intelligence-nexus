"""Relationship Analysis Agent — documented, typed, evidence-linked relationships.

Relationships come ONLY from explicit lexical evidence in a sentence (e.g. "A met B",
"A sanctioned B"). Mere co-occurrence is stored separately as CO_MENTIONED with status
'co_occurrence_only' and never interpreted as affiliation or influence."""
from __future__ import annotations

from collections import defaultdict

import networkx as nx

from ..nlp.dates import extract_event_date
import re

from ..nlp.lexicon import is_hypothetical, match_relations

MODIFIER_RX = re.compile(r"[-\s](backed|aligned|allied|linked|supported|affiliated|sponsored|led)\b", re.I)
from .base import Agent, AgentResult, Context, add_finding, check, clear_findings, row, rows

ACTOR_TYPES = {"country", "person", "organization", "military", "armed_group", "government_body", "intergovernmental",
               "company", "media", "think_tank", "lobby", "group"}


def sentence_mentions(conn, inv_id: int) -> dict[tuple[int, str], list[dict]]:
    out = defaultdict(list)
    for m in rows(conn, """SELECT m.source_id, m.sentence, m.surface, e.id entity_id, e.canonical_name, e.type
                           FROM entity_mentions m JOIN entities e ON e.id=m.entity_id WHERE m.investigation_id=?""", (inv_id,)):
        out[(m["source_id"], m["sentence"])].append(m)
    return out


SUBJ_WINDOW = 90   # max chars between subject mention end and the relation cue
OBJ_WINDOW = 70    # max chars between relation cue and object mention


def extract_relations(sentence: str, ments: list[dict]) -> list[tuple[dict, dict, str, int]]:
    actors, modifiers = [], []
    for m in ments:
        if m["type"] in ACTOR_TYPES or m["type"] == "location":
            pos = sentence.find(m["surface"])
            if pos < 0:
                continue
            mod = MODIFIER_RX.match(sentence, pos + len(m["surface"]))
            if mod:  # "Iran-backed group": modifier of another actor, not a party to the clause
                modifiers.append((pos, m, mod))
                continue
            actors.append((pos, m))
    actors.sort(key=lambda x: x[0])
    out = []
    # explicit compounds: "Iran-backed Houthis" -> Iran SUPPORTS Houthis (only if the backed actor is named right after)
    for pos, m, mod in modifiers:
        nxt = next((a for a in actors if 0 <= a[0] - mod.end() <= 2), None)
        if nxt and nxt[1]["entity_id"] != m["entity_id"] and mod.group(1).lower() in ("backed", "supported", "sponsored", "aligned", "allied"):
            out.append((m, nxt[1], "SUPPORTS" if mod.group(1).lower() in ("backed", "supported", "sponsored") else "ALIGNED_WITH", 3))
    if len({a[1]["entity_id"] for a in actors}) < 2:
        return out
    for rtype, score, vpos in match_relations(sentence):
        if vpos > 0 and sentence[vpos - 1] == "-":
            continue  # compound cue handled above
        subj = [a for a in actors if a[0] < vpos and a[1]["type"] != "location" and vpos - (a[0] + len(a[1]["surface"])) <= SUBJ_WINDOW]
        obj = [a for a in actors if a[0] > vpos and a[0] - vpos <= OBJ_WINDOW]
        if not subj or not obj:
            continue
        s = subj[-1][1]
        o = next((a[1] for a in obj if a[1]["entity_id"] != s["entity_id"]), None)
        if o is None or (o["type"] == "location" and rtype not in ("ATTACKED", "DEPLOYED_FORCES", "MET_WITH")):
            continue
        if score < 0 and is_hypothetical(sentence, vpos) and rtype not in ("THREATENED",):
            rtype, score = f"POTENTIAL_{rtype}", score / 2
        out.append((s, o, rtype, score))
    return out


class RelationshipAgent(Agent):
    name = "relationship"
    title = "Network Analysis Agent"
    responsibility = "Identify documented relationships and build the entity network with evidence, dates, confidence and status."
    inputs = ["entity_mentions", "sources.origin_group"]
    outputs = ["relationships (typed, evidence excerpt, date, confidence, verification status)", "network metrics"]
    criteria = ["every relationship cites a source sentence", "co-occurrence never labelled as a documented relationship",
                "corroborated only with ≥2 independent origin groups"]
    depends_on = ["verification"]

    def run(self, ctx: Context) -> AgentResult:
        with ctx.conn() as conn:
            conn.execute("DELETE FROM relationships WHERE investigation_id=?", (ctx.investigation_id,))
            clear_findings(conn, ctx.investigation_id, self.name)
            srcs = {s["id"]: s for s in ctx.sources(conn)}
            found = []  # (src_ent, dst_ent, type, source_id, sentence)
            pair_groups = defaultdict(set)
            pair_first = {}
            for (sid, sent), ments in sentence_mentions(conn, ctx.investigation_id).items():
                for s, o, rtype, _ in extract_relations(sent, ments):
                    found.append((s["entity_id"], o["entity_id"], rtype, sid, sent))
                ids = sorted({m["entity_id"] for m in ments if m["type"] in ACTOR_TYPES})
                for i in range(len(ids)):
                    for j in range(i + 1, len(ids)):
                        pair_groups[(ids[i], ids[j])].add(srcs[sid]["origin_group"] or str(sid))
                        pair_first.setdefault((ids[i], ids[j]), (sid, sent))
            support = defaultdict(set)
            for a, b, t, sid, _ in found:
                support[(a, b, t)].add(srcs[sid]["origin_group"] or str(sid))
            seen = set()
            n_doc = 0
            for a, b, t, sid, sent in found:
                key = (a, b, t, sid)
                if key in seen:
                    continue
                seen.add(key)
                k = len(support[(a, b, t)])
                status = "corroborated" if k >= 2 else "single_source"
                conf = "moderate" if k >= 2 and srcs[sid]["reliability"] in "AB" else ("low" if k < 2 else "moderate")
                if k >= 3 and srcs[sid]["reliability"] in "AB":
                    conf = "high"
                date, _ = extract_event_date(sent, srcs[sid]["published_at"])
                conn.execute("""INSERT INTO relationships (investigation_id, src_entity_id, dst_entity_id, rel_type, source_id, excerpt,
                    event_date, confidence, verification_status, method) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                             (ctx.investigation_id, a, b, t, sid, sent, date, conf, status, "lexical_pattern"))
                n_doc += 1
            co = sorted(((p, g) for p, g in pair_groups.items() if len(g) >= 2), key=lambda x: -len(x[1]))[:40]
            for (a, b), g in co:
                sid, sent = pair_first[(a, b)]
                conn.execute("""INSERT INTO relationships (investigation_id, src_entity_id, dst_entity_id, rel_type, source_id, excerpt,
                    event_date, confidence, verification_status, method) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                             (ctx.investigation_id, a, b, "CO_MENTIONED", sid, sent, None, "low", "co_occurrence_only", f"co-occurrence in {len(g)} origin groups"))
            g = build_graph(conn, ctx.investigation_id)
            metrics = graph_metrics(g)
            add_finding(conn, ctx.investigation_id, self.name, "network", "Network structure",
                        {**metrics, "caveat": "Centrality reflects reporting attention in collected sources, not real-world power or affiliation. Co-mention and correlation are not evidence of coordination, attribution, or intent.",
                         "correlation_is_not_attribution": True},
                        "assessment", "low")
        return AgentResult(f"{n_doc} documented relationships, {len(co)} co-occurrence links; graph {metrics['nodes']} nodes / {metrics['edges']} edges.",
                           {"documented": n_doc, "co_occurrence": len(co), **metrics})

    def evaluate(self, ctx, result):
        with ctx.conn() as conn:
            bad = row(conn, """SELECT COUNT(*) n FROM relationships WHERE investigation_id=? AND rel_type='CO_MENTIONED'
                AND verification_status!='co_occurrence_only'""", (ctx.investigation_id,))["n"]
            noev = row(conn, "SELECT COUNT(*) n FROM relationships WHERE investigation_id=? AND (excerpt IS NULL OR excerpt='')", (ctx.investigation_id,))["n"]
        return {"passed": bad == 0 and noev == 0, "checks": [check("co_occurrence_labelled", bad == 0), check("evidence_present", noev == 0)]}


def build_graph(conn, inv_id: int) -> nx.MultiDiGraph:
    g = nx.MultiDiGraph()
    for r in rows(conn, """SELECT r.*, a.canonical_name an, a.type at, b.canonical_name bn, b.type bt FROM relationships r
                          JOIN entities a ON a.id=r.src_entity_id JOIN entities b ON b.id=r.dst_entity_id WHERE r.investigation_id=?""", (inv_id,)):
        g.add_node(r["src_entity_id"], label=r["an"], type=r["at"])
        g.add_node(r["dst_entity_id"], label=r["bn"], type=r["bt"])
        g.add_edge(r["src_entity_id"], r["dst_entity_id"], type=r["rel_type"], id=r["id"])
    return g


def graph_metrics(g: nx.MultiDiGraph) -> dict:
    if g.number_of_nodes() == 0:
        return {"nodes": 0, "edges": 0, "top_degree": [], "top_betweenness": [], "communities": 0}
    simple = nx.Graph(g.to_undirected())
    deg = nx.degree_centrality(simple)
    btw = nx.betweenness_centrality(simple) if simple.number_of_nodes() < 400 else {}
    comms = list(nx.algorithms.community.greedy_modularity_communities(simple)) if simple.number_of_edges() else []
    lab = lambda n: g.nodes[n].get("label")
    return {"nodes": g.number_of_nodes(), "edges": g.number_of_edges(),
            "top_degree": [{"entity": lab(n), "degree_centrality": round(v, 3)} for n, v in sorted(deg.items(), key=lambda x: -x[1])[:8]],
            "top_betweenness": [{"entity": lab(n), "betweenness": round(v, 3)} for n, v in sorted(btw.items(), key=lambda x: -x[1])[:8]],
            "communities": len(comms),
            "community_members": [[lab(n) for n in list(c)[:8]] for c in comms[:5]]}
