"""Influence Operations Agent — narratives, framing, propagation and coordination INDICATORS.

It distinguishes organic convergence from coordination evidence: shared wording across
outlets is reported only as an indicator (it is commonly explained by wire syndication,
press releases or shared official statements) and never as attribution of a campaign."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from ..db import jload
from ..nlp.lexicon import FRAMES_RX
from ..nlp.text import jaccard, normalize_arabic, shingles, split_sentences
from ..nlp.vectors import pairwise_similarity
from .base import Agent, AgentResult, Context, add_finding, check, clear_findings
from .verification import _UF

CAVEAT = ("Indicators only. Convergent framing or wording is frequently organic (shared wire copy, official statements, "
          "press releases). No account, outlet or state is labelled as coordinated or malicious on this basis.")


def _ts(s):
    try:
        return datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None


class InfluenceAgent(Agent):
    name = "influence"
    title = "Narrative Intelligence Agent"
    responsibility = "Examine narratives, framing, propagation and publicly observable coordination indicators."
    inputs = ["sources (title, lead, publisher, affiliation, timestamps, origin group)"]
    outputs = ["narrative clusters with propagation order", "framing by outlet affiliation", "coordination indicators with caveats"]
    criteria = ["every narrative lists its member sources", "indicators carry an explicit organic-explanation caveat",
                "no actor labelled coordinated/malicious"]
    depends_on = ["verification"]

    def run(self, ctx: Context) -> AgentResult:
        with ctx.conn() as conn:
            clear_findings(conn, ctx.investigation_id, self.name)
            srcs = ctx.sources(conn)
            if len(srcs) < 2:
                return AgentResult("Too few sources for narrative analysis.", {"narratives": 0})
            texts = [f"{s['title']}. " + " ".join(split_sentences(s["content"])[:2]) for s in srcs]
            sim = pairwise_similarity(texts)
            uf = _UF(range(len(srcs)))
            for i in range(len(srcs)):
                for j in range(i + 1, len(srcs)):
                    if sim[i, j] >= 0.28:
                        uf.union(i, j)
            clusters = defaultdict(list)
            for i in range(len(srcs)):
                clusters[uf.find(i)].append(i)
            tf = TfidfVectorizer(max_features=3000, ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
            X = tf.fit_transform([normalize_arabic(t.lower()) for t in texts])
            vocab = np.array(tf.get_feature_names_out())
            n_narr = 0
            for members in sorted(clusters.values(), key=len, reverse=True):
                if len(members) < 2:
                    continue
                n_narr += 1
                centroid = np.asarray(X[members].mean(axis=0)).ravel()
                keywords = vocab[centroid.argsort()[::-1][:6]].tolist()
                ms = sorted(members, key=lambda i: srcs[i]["published_at"] or "9999")
                frames = Counter()
                for i in members:
                    for f, rx in FRAMES_RX.items():
                        if rx.search(texts[i]):
                            frames[f] += 1
                times = [t for t in (_ts(srcs[i]["published_at"]) for i in ms) if t]
                span_h = round((max(times) - min(times)).total_seconds() / 3600, 1) if len(times) > 1 else None
                origins = {srcs[i]["origin_group"] for i in members}
                indicators = []
                for a in members:
                    for b in members:
                        if a < b and srcs[a]["origin_group"] != srcs[b]["origin_group"] and len(srcs[a]["content"]) > 300 and len(srcs[b]["content"]) > 300:
                            j = jaccard(shingles(srcs[a]["content"]), shingles(srcs[b]["content"]))
                            ta, tb = _ts(srcs[a]["published_at"]), _ts(srcs[b]["published_at"])
                            if j >= 0.25 and ta and tb and abs((ta - tb).total_seconds()) <= 6 * 3600:
                                indicators.append({"sources": [srcs[a]["id"], srcs[b]["id"]], "shared_5gram_jaccard": round(j, 2),
                                                   "type": "near-identical wording across different origin groups within 6h"})
                add_finding(conn, ctx.investigation_id, self.name, "narrative", " / ".join(keywords[:3]), {
                    "keywords": keywords, "source_ids": [srcs[i]["id"] for i in ms],
                    "propagation": [{"source_id": srcs[i]["id"], "publisher": srcs[i]["publisher"], "published_at": srcs[i]["published_at"],
                                     "affiliation": jload(srcs[i]["meta"], {}).get("state_affiliation"), "title": srcs[i]["title"]} for i in ms],
                    "first_seen": srcs[ms[0]]["publisher"], "span_hours": span_h, "independent_origins": len(origins),
                    "frames": dict(frames), "coordination_indicators": indicators[:10], "caveat": CAVEAT}, "assessment", "low")
            by_aff = defaultdict(Counter)
            n_aff = Counter()
            for s, t in zip(srcs, texts):
                aff = jload(s["meta"], {}).get("state_affiliation") or "no declared state affiliation"
                n_aff[aff] += 1
                for f, rx in FRAMES_RX.items():
                    if rx.search(t + " " + s["content"][:1500]):
                        by_aff[aff][f] += 1
            framing = {aff: {"sources": n_aff[aff], "frames": dict(c)} for aff, c in by_aff.items()}
            add_finding(conn, ctx.investigation_id, self.name, "framing", "Framing by outlet affiliation",
                        {"by_affiliation": framing, "caveat": CAVEAT, "method": "lexicon frame hits in title+lead+first 1500 chars"}, "assessment", "low")
        return AgentResult(f"{n_narr} multi-source narrative clusters; framing compared across {len(framing)} affiliation groups.",
                           {"narratives": n_narr, "affiliation_groups": len(framing)})

    def evaluate(self, ctx, result):
        from .base import rows

        with ctx.conn() as conn:
            fs = rows(conn, "SELECT payload FROM findings WHERE investigation_id=? AND agent='influence'", (ctx.investigation_id,))
        ok = all("caveat" in jload(f["payload"], {}) for f in fs)
        return {"passed": ok, "checks": [check("caveats_present", ok)]}
