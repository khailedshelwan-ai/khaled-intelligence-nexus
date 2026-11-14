"""Research Agent — plans queries, runs collectors, fetches full text (robots-aware),
stores documents with provenance and reuses relevant knowledge-base records."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from ..collection.fetcher import Fetcher, RobotsDisallowed, extract_html
from ..collection.sources import COLLECTORS, DEFAULT_COLLECTORS, RawItem, note_collector
from ..collection.store import Document, link_source, near_duplicate_title, store_document
from ..nlp.text import normalize_arabic
from ..security import UnsafeURLError
from .base import Agent, AgentResult, Context, check, rows

COUNTER_TERMS = {"en": ["denied", "disputed"], "ar": ["نفي"]}


def build_plan(query: str, params: dict) -> dict:
    """Structured investigation plan: primary queries, language variants, adversarial
    (red-team) counter-queries, and collectors to use."""
    langs = params.get("languages") or ["en"]
    queries = [{"q": query, "lang": "en" if "en" in langs else langs[0], "purpose": "primary"}]
    if params.get("query_ar") and "ar" in langs:
        queries.append({"q": params["query_ar"], "lang": "ar", "purpose": "primary_arabic"})
    for extra in params.get("extra_queries", [])[:5]:
        queries.append({"q": extra, "lang": "en", "purpose": "analyst_supplied"})
    if params.get("counter_search", True):
        queries.append({"q": f"{query} {COUNTER_TERMS['en'][0]}", "lang": "en", "purpose": "red_team_counter_search"})
        if params.get("query_ar") and "ar" in langs:
            queries.append({"q": f"{params['query_ar']} {COUNTER_TERMS['ar'][0]}", "lang": "ar", "purpose": "red_team_counter_search"})
    return {"queries": queries, "collectors": params.get("collectors") or DEFAULT_COLLECTORS,
            "max_sources": int(params.get("max_sources", 30)), "urls": params.get("urls", []),
            "reuse_knowledge_base": params.get("reuse_kb", True)}


class ResearchAgent(Agent):
    name = "research"
    title = "OSINT Research Agent"
    responsibility = "Discover and collect relevant public information according to the investigation plan."
    inputs = ["investigation query & params", "collector adapters", "knowledge base"]
    outputs = ["sources (with URL, publisher, published/retrieved timestamps, content hash)", "investigation_sources links"]
    criteria = ["≥1 source collected from a live integration", "every source has URL or file provenance and retrieved_at",
                "no duplicate content hashes", "collector errors recorded, not hidden"]
    critical = True

    def run(self, ctx: Context) -> AgentResult:
        plan = build_plan(ctx.query, ctx.params)
        fetcher = Fetcher(min_interval=1.0)
        errors, items = [], []
        try:
            for q in plan["queries"]:
                for cname in plan["collectors"]:
                    c = COLLECTORS.get(cname)
                    if not c:
                        errors.append(f"{cname}: unknown collector")
                        continue
                    ok, status = c.available()
                    if not ok:
                        errors.append(f"{cname}: {status}")
                        continue
                    if q["purpose"] == "red_team_counter_search" and cname not in ("bing_news", "ddgs"):
                        continue
                    if cname == "wikipedia" and q["purpose"] != "primary" and q["purpose"] != "primary_arabic":
                        continue
                    try:
                        limit = 3 if cname == "wikipedia" else (8 if q["purpose"] == "red_team_counter_search" else 15)
                        got = c.search(fetcher, q["q"], q["lang"], limit)
                        note_collector(cname, None)
                        for it in got:
                            it.meta["purpose"] = q["purpose"]
                            it.meta["query"] = q["q"]
                        items.extend(got)
                        ctx.log(f"{cname} [{q['purpose']}] '{q['q']}': {len(got)} items")
                    except Exception as e:
                        errors.append(f"{cname} '{q['q']}': {e.__class__.__name__}: {str(e)[:160]}")
                        note_collector(cname, f"{e.__class__.__name__}: {e}")
            for u in plan["urls"]:
                items.insert(0, RawItem(u, u, "", "user_url", meta={"purpose": "analyst_supplied", "query": "user URL"}))

            # dedup by URL and fuzzy title; keep relevance order (primary first)
            seen_urls, seen_titles, picked = set(), [], []
            terms = [normalize_arabic(t.lower()) for t in (ctx.query + " " + ctx.params.get("query_ar", "")).split() if len(t) > 2]
            for it in items:
                if not it.url or it.url in seen_urls:
                    continue
                if it.title and near_duplicate_title(it.title, seen_titles):
                    continue
                seen_urls.add(it.url)
                if it.title:
                    seen_titles.append(it.title)
                hay = normalize_arabic(f"{it.title} {it.snippet}".lower())
                agg = any(d in it.url for d in ("msn.com/", "yahoo.com/", "news.google.com/"))  # usually JS/snippet-only
                it.meta["relevance"] = sum(t in hay for t in terms) + (2 if it.collector == "user_url" else 0) - (1 if agg else 0)
                picked.append(it)
            primary = [i for i in picked if i.meta.get("purpose") != "red_team_counter_search"]
            counter = [i for i in picked if i.meta.get("purpose") == "red_team_counter_search"]
            primary.sort(key=lambda i: -i.meta["relevance"])
            budget = plan["max_sources"]
            selected = primary[: max(1, budget - min(len(counter), 6))] + counter[:6]

            def fetch(it: RawItem):
                if it.meta.get("full_text_from_api"):
                    return it, it.snippet, {}, None
                try:
                    r = fetcher.get(it.url)
                    if r.status >= 400:
                        return it, None, {}, f"HTTP {r.status}"
                    if "html" not in r.content_type and "xml" not in r.content_type and r.content_type:
                        if "pdf" in r.content_type:
                            from ..collection.documents import parse_document

                            d = parse_document("remote.pdf", r.body)
                            return it, d["text"], {"title": d["title"]}, None
                        return it, None, {}, f"unsupported content-type {r.content_type[:40]}"
                    ex = extract_html(r.body.decode("utf-8", errors="replace"), r.final_url)
                    return it, ex["text"], ex, None
                except RobotsDisallowed:
                    return it, None, {}, "robots.txt disallows fetch"
                except UnsafeURLError as e:
                    return it, None, {}, f"blocked by SSRF guard: {e}"
                except Exception as e:
                    return it, None, {}, f"{e.__class__.__name__}: {str(e)[:120]}"

            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(fetch, selected))
        finally:
            fetcher.close()

        new = reused = full = snippet = 0
        fetch_notes = []
        with ctx.conn() as conn:
            for it, text, ex, err in results:
                full_ok = bool(text and len(text) >= 400)
                body = text if full_ok else "\n".join(x for x in (it.title, it.snippet) if x)
                if err:
                    fetch_notes.append({"url": it.url, "note": err})
                if not body or len(body) < 30:
                    continue
                published = it.published or _norm_date(ex.get("date"))
                doc = Document(url=it.url, title=it.title or ex.get("title") or it.url, content=body, collector=it.collector,
                               published_at=published, publisher_hint=it.publisher_hint or ex.get("sitename"),
                               author=ex.get("author"), full_text=full_ok,
                               meta={**it.meta, "fetch_note": err, "published_source": "feed" if it.published else ("page_metadata" if published else None)})
                try:
                    sid, is_new = store_document(conn, doc)
                except ValueError:
                    continue
                prov = "retrieved" if is_new else "knowledge_base"
                link_source(conn, ctx.investigation_id, sid, prov, it.meta.get("query"))
                new += is_new
                reused += (not is_new)
                full += full_ok
                snippet += (not full_ok)
            kb_linked = 0
            if plan["reuse_knowledge_base"]:
                kb_linked = reuse_from_kb(conn, ctx.investigation_id, ctx.query)
        return AgentResult(
            f"Collected {new} new and {reused} previously-known sources ({full} full text, {snippet} snippet-only); "
            f"{kb_linked} historical records linked from the knowledge base; {len(errors)} collector issues.",
            {"plan": plan, "candidates": len(items), "selected": len(selected), "new_sources": new, "known_sources": reused,
             "full_text": full, "snippet_only": snippet, "kb_linked": kb_linked, "collector_issues": errors, "fetch_notes": fetch_notes[:40]})

    def evaluate(self, ctx, result):
        with ctx.conn() as conn:
            srcs = ctx.sources(conn)
        n = len(srcs)
        return {"passed": n > 0, "checks": [
            check("sources_collected", n > 0, f"{n} sources linked"),
            check("provenance_complete", all((s["url"] or s["collector"] == "user_file") and s["retrieved_at"] for s in srcs)),
            check("unique_hashes", len({s["content_hash"] for s in srcs}) == n),
            check("errors_recorded", isinstance(result.metrics.get("collector_issues"), list)),
        ]}


def _norm_date(d):
    if not d:
        return None
    from ..collection.sources import _iso

    return _iso(d) or (d + "T00:00:00+00:00" if len(d) == 10 else None)


def reuse_from_kb(conn, inv_id: int, query: str, limit: int = 10) -> int:
    """Link relevant historical sources from earlier investigations (FTS5 BM25). They keep
    their original retrieved_at/published_at and are marked provenance='knowledge_base'."""
    terms = [t for t in query.replace('"', " ").split() if len(t) > 2]
    if not terms:
        return 0
    key_terms = sorted(terms, key=len, reverse=True)[:3]  # require all of the most specific terms
    if getattr(conn, "dialect", "sqlite") == "postgres":
        from ..search import fts_search
        hits = [{"id": i} for i in fts_search(conn, " ".join(key_terms), limit * 3)]
    else:
        fts_q = " AND ".join(f'"{t}"' for t in key_terms)
        try:
            hits = rows(conn, """SELECT rowid AS id FROM sources_fts WHERE sources_fts MATCH ? ORDER BY bm25(sources_fts) LIMIT ?""",
                        (fts_q, limit * 3))
        except Exception:
            return 0
    n = 0
    for h in hits:
        if n >= limit:
            break
        if link_source(conn, inv_id, h["id"], "knowledge_base", "kb_reuse"):
            n += 1
    return n
