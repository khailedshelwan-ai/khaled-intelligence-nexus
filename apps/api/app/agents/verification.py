"""Source Verification Agent — source independence (origin groups), claim extraction,
cross-source corroboration and contradiction detection, epistemic labelling.

Methodology (transparent, rule-based):
* Corroboration/contradiction links are only formed between statements published within
  2 days of each other (similar reports of separate incidents are not corroboration), and
  counted quantities must agree ("two drones" vs "three drones" -> numeric conflict).
* Origin group = the earliest identifiable originator of a text: wire attribution
  ("(Reuters) -", "told AFP", aggregator copy of Reuters), near-duplicate content
  (5-gram shingle Jaccard ≥ 0.45 / fuzzy title ≥ 90), else the publisher. Copies of the same
  origin count ONCE toward corroboration.
* verified_fact  : ≥2 independent origin groups incl. one grade A/B source, or ≥3 groups;
                   and no detected contradiction. For attributed statements ("X said ...")
                   verification concerns that the statement was made, not its truth.
* contested      : at least one contradicting item (negation/denial mismatch or numeric conflict).
* reported_claim : everything else (single-source or weakly corroborated).
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz

from ..db import jdump
from ..nlp.lexicon import ACCORDING_TO, ATTRIBUTION_AR, ATTRIBUTION_EN
from ..nlp.text import has_negation, jaccard, normalize_arabic, numbers, shingles  # noqa: F401
from ..nlp.vectors import pairwise_similarity
from .base import Agent, AgentResult, Context, check, row, rows

WIRE_RX = {
    "reuters": re.compile(r"\((?:Reuters)\)|\bReuters\s*[-–—]|told Reuters|Reuters reported|\bرويترز\b", re.I),
    "ap": re.compile(r"\((?:AP)\)|\bAssociated Press\b|told the AP|\bأسوشيتد برس\b"),
    "afp": re.compile(r"\((?:AFP)\)|\bAFP\b\s*[-–—]|told AFP|\bفرانس برس\b"),
}
ANON_RX = re.compile(r"\b(sources?|officials? said|people familiar|unnamed|anonymity|diplomats? said)\b|مصادر|مسؤولون|طلب عدم الكشف", re.I)
MAX_CLAIMS_PER_SOURCE = 10
SUPPORT_SIM = 0.36
CANDIDATE_SIM = 0.30


class _UF:
    def __init__(self, items):
        self.p = {i: i for i in items}

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def assign_origin_groups(conn, srcs: list[dict]) -> dict[int, str]:
    base = {}
    for s in srcs:
        g = None
        txt = (s["content"] or "")[:1500]
        for wire, rx in WIRE_RX.items():
            if rx.search(txt) or (s["publisher"] or "").lower().startswith({"reuters": "reuters", "ap": "associated press", "afp": "afp"}[wire]):
                g = f"wire:{wire}"
                break
        base[s["id"]] = g or f"pub:{(s['publisher'] or s['domain'] or 'unknown').lower()}"
    uf = _UF([s["id"] for s in srcs])
    sh = {s["id"]: shingles(s["content"]) for s in srcs if s["full_text"] and len(s["content"]) > 300}
    for i, a in enumerate(srcs):
        for b in srcs[i + 1 :]:
            if a["id"] in sh and b["id"] in sh and jaccard(sh[a["id"]], sh[b["id"]]) >= 0.45:
                uf.union(a["id"], b["id"])
            elif a["title"] and b["title"] and fuzz.token_set_ratio(a["title"], b["title"]) >= 90 and len(a["title"]) > 30:
                uf.union(a["id"], b["id"])
    # group label: prefer wire label inside component
    comp: dict[int, list[int]] = {}
    for s in srcs:
        comp.setdefault(uf.find(s["id"]), []).append(s["id"])
    out = {}
    for members in comp.values():
        labels = sorted({base[m] for m in members}, key=lambda g: (not g.startswith("wire:"), g))
        for m in members:
            out[m] = labels[0] if len(members) > 1 else base[m]
    for sid, g in out.items():
        conn.execute("UPDATE sources SET origin_group=? WHERE id=?", (g, sid))
    return out


def extract_claims(src: dict, sentences: list[str], query_terms: list[str]) -> list[dict]:
    cands, seen = [], set()
    for sent in sentences:
        if sent in seen:
            continue
        seen.add(sent)
        attributed = bool(ATTRIBUTION_EN.search(sent) or ATTRIBUTION_AR.search(sent))
        has_num = bool(numbers(sent))
        if not attributed and not has_num and sent != src["title"]:
            continue
        claimant = None
        m = ACCORDING_TO.search(sent)
        if m:
            claimant = m.group(1).strip()
        hay = normalize_arabic(sent.lower())
        score = sum(t in hay for t in query_terms) * 2 + attributed + has_num + (1 if sent == src["title"] else 0)
        cands.append({"text": sent, "claimant": claimant, "attributed": attributed, "score": score, "anon": bool(ANON_RX.search(sent))})
    cands.sort(key=lambda c: -c["score"])
    return [c for c in cands if c["score"] > 0][:MAX_CLAIMS_PER_SOURCE]


_QTY = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(%|percent|million|billion|thousand|ألف|مليون|مليار)?\s+([A-Za-z\u0600-\u06FF]{3,})")


_NUMWORDS = {w: str(i) for i, w in enumerate(["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"])}
_NUMWORDS_RX = re.compile(r"\b(" + "|".join(_NUMWORDS) + r")\b", re.I)
CORROBORATION_WINDOW_DAYS = 2


def _singular(w: str) -> str:
    return w[:-1] if w.endswith("s") and len(w) > 3 else w


def quantities(s: str) -> list[tuple[float, str]]:
    """(value, unit-or-counted-noun) pairs, e.g. '12 drones' / 'two drones' -> (n, 'drone'); years ignored."""
    out = []
    s = _NUMWORDS_RX.sub(lambda m: _NUMWORDS[m.group(1).lower()], s or "")
    for m in _QTY.finditer(s):
        v = float(m.group(1).replace(",", ""))
        if 1900 <= v <= 2100 and not m.group(2):
            continue
        out.append((v, _singular((m.group(2) or m.group(3)).lower())))
    return out


def _days_apart(a: str | None, b: str | None) -> float | None:
    from datetime import datetime

    try:
        return abs((datetime.fromisoformat(a) - datetime.fromisoformat(b)).total_seconds()) / 86400
    except (TypeError, ValueError):
        return None


def stance(a: str, b: str, sim: float) -> tuple[str, str]:
    """Return (stance of b toward a, reason)."""
    if has_negation(a) != has_negation(b) and sim >= CANDIDATE_SIM:
        return "contradicts", "possible contradiction: negation/denial mismatch between similar statements (analyst review)"
    qa, qb = quantities(a), quantities(b)
    if qa and qb and sim >= 0.40:
        for (va, ua) in qa:
            for (vb, ub) in qb:
                if ua == ub and va > 0 and abs(va - vb) / max(va, vb) > 0.15:
                    return "contradicts", f"numeric conflict ({va:g} vs {vb:g} {ua})"
    return "supports", f"semantic similarity {sim:.2f}"


class VerificationAgent(Agent):
    name = "verification"
    title = "Source Verification Agent"
    responsibility = "Assess source reliability & independence, extract material claims, corroborate and flag contradictions."
    inputs = ["sources", "entity_mentions (sentences)"]
    outputs = ["sources.origin_group", "claims with epistemic labels/confidence", "claim_evidence (supports/contradicts)"]
    criteria = ["copies of one origin never counted as independent corroboration", "every claim text occurs verbatim in its source",
                "every verified_fact has ≥2 independent origin groups"]
    depends_on = ["entity"]
    critical = True

    def run(self, ctx: Context) -> AgentResult:
        from .entity import document_sentences

        terms = [normalize_arabic(t.lower()) for t in (ctx.query + " " + ctx.params.get("query_ar", "")).split() if len(t) > 2]
        with ctx.conn() as conn:
            conn.execute("DELETE FROM claims WHERE investigation_id=?", (ctx.investigation_id,))
            srcs = ctx.sources(conn)
            groups = assign_origin_groups(conn, srcs)
            by_id = {s["id"]: s for s in srcs}
            claims = []
            for s in srcs:
                for c in extract_claims(s, document_sentences(s), terms):
                    claims.append({**c, "source_id": s["id"]})
            sim = pairwise_similarity([c["text"] for c in claims]) if claims else None
            uf = _UF(range(len(claims)))
            evidence: dict[int, list] = {i: [] for i in range(len(claims))}
            for i in range(len(claims)):
                for j in range(i + 1, len(claims)):
                    if claims[i]["source_id"] == claims[j]["source_id"] or sim[i, j] < CANDIDATE_SIM:
                        continue
                    # statements must refer to the same time frame: similar reports of separate incidents
                    # days apart neither corroborate nor contradict each other
                    gap = _days_apart(by_id[claims[i]["source_id"]]["published_at"], by_id[claims[j]["source_id"]]["published_at"])
                    if gap is not None and gap > CORROBORATION_WINDOW_DAYS:
                        continue
                    st, reason = stance(claims[i]["text"], claims[j]["text"], float(sim[i, j]))
                    if st == "supports" and sim[i, j] < SUPPORT_SIM:
                        continue
                    evidence[i].append((j, st, float(sim[i, j]), reason))
                    evidence[j].append((i, st, float(sim[i, j]), reason))
                    if st == "supports":
                        uf.union(i, j)
            counts = {"verified_fact": 0, "reported_claim": 0, "contested": 0}
            for i, c in enumerate(claims):
                src = by_id[c["source_id"]]
                sup = {j for j, st, _, _ in evidence[i] if st == "supports"}
                con = [(j, r) for j, st, _, r in evidence[i] if st == "contradicts"]
                grp = {groups[c["source_id"]]} | {groups[claims[j]["source_id"]] for j in sup}
                grades = {src["reliability"]} | {by_id[claims[j]["source_id"]]["reliability"] for j in sup}
                n_ind = len(grp)
                if con:
                    label, status = "contested", "contested"
                elif (n_ind >= 2 and grades & {"A", "B"}) or n_ind >= 3:
                    label, status = "verified_fact", "corroborated"
                else:
                    label, status = "reported_claim", "single_source" if n_ind == 1 else "corroborated"
                conf = "high" if label == "verified_fact" and n_ind >= 3 and grades & {"A", "B"} else ("moderate" if label == "verified_fact" else "low")
                quality = ("official primary statement" if src["source_type"] == "official" else
                           "full-text secondary report" if src["full_text"] else "headline/snippet only")
                qs = []
                if n_ind == 1:
                    qs.append("Seek independent confirmation from a separate origin.")
                if con:
                    qs.append("Resolve conflict with " + ", ".join(f"[S{claims[j]['source_id']}]" for j, _ in con[:4]) + ".")
                if c["anon"]:
                    qs.append("Relies on anonymous sourcing; identify on-record confirmation.")
                if not src["full_text"]:
                    qs.append("Only headline/snippet retrieved; read full original before relying on it.")
                if c["attributed"]:
                    qs.append("Attributed statement: corroboration shows it was said, not that it is true.")
                counts[label] += 1
                cur = conn.execute(
                    """INSERT INTO claims (investigation_id, claim_key, text, claimant, source_id, cluster_id, epistemic_label,
                       verification_status, confidence, evidence_quality, independent_sources, outstanding_questions)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (ctx.investigation_id, f"C-{i + 1:04d}", c["text"], c["claimant"], c["source_id"], uf.find(i), label, status, conf,
                     quality, n_ind, jdump(qs)))
                cid = cur.lastrowid
                for j, st, s_, reason in evidence[i]:
                    conn.execute("INSERT INTO claim_evidence (claim_id, source_id, stance, excerpt, similarity, reason) VALUES (?,?,?,?,?,?)",
                                 (cid, claims[j]["source_id"], st, claims[j]["text"], round(s_, 3), reason))
            n_groups = len(set(groups.values()))
        return AgentResult(
            f"{len(srcs)} sources in {n_groups} independent origin groups; {len(claims)} claims: "
            f"{counts['verified_fact']} verified, {counts['reported_claim']} reported, {counts['contested']} contested.",
            {"sources": len(srcs), "origin_groups": n_groups, "claims": len(claims), **counts})

    def evaluate(self, ctx, result):
        with ctx.conn() as conn:
            bad_text = row(conn, """SELECT COUNT(*) n FROM claims c JOIN sources s ON s.id=c.source_id WHERE c.investigation_id=?
                AND instr(s.content, c.text)=0 AND instr(s.title, c.text)=0""", (ctx.investigation_id,))["n"]
            bad_ver = row(conn, "SELECT COUNT(*) n FROM claims WHERE investigation_id=? AND epistemic_label='verified_fact' AND independent_sources<2",
                          (ctx.investigation_id,))["n"]
        return {"passed": bad_text == 0 and bad_ver == 0, "checks": [
            check("claims_verbatim", bad_text == 0, f"{bad_text} claims not verbatim"),
            check("verified_requires_independence", bad_ver == 0, f"{bad_ver} violations")]}
