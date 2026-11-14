"""Collector adapters. Each returns `RawItem`s with provenance; none fabricates content.

Status of each adapter is reported by `collector_status()` and shown in Settings.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, quote_plus, urlparse

import feedparser

from ..config import get_settings
from .fetcher import Fetcher, RobotsDisallowed

log = logging.getLogger(__name__)


@dataclass
class RawItem:
    url: str
    title: str
    snippet: str
    collector: str
    publisher_hint: str | None = None
    published: str | None = None
    language: str | None = None
    meta: dict = field(default_factory=dict)


def _iso(dt_str: str | None) -> str | None:
    if not dt_str:
        return None
    try:
        dt = parsedate_to_datetime(dt_str)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _strip_html(s: str) -> str:
    from bs4 import BeautifulSoup

    return BeautifulSoup(s or "", "lxml").get_text(" ", strip=True)


class Collector:
    name = "base"
    description = ""
    requires: list[str] = []

    def available(self) -> tuple[bool, str]:
        return True, "ready"

    def search(self, fetcher: Fetcher, query: str, language: str = "en", limit: int = 20) -> list[RawItem]:
        raise NotImplementedError


class BingNewsRSS(Collector):
    name = "bing_news"
    description = "Bing News search RSS (robots.txt-permitted; personal, non-commercial research use per feed terms)"

    def search(self, fetcher, query, language="en", limit=20):
        lang = "&setlang=ar&cc=SA" if language == "ar" else "&setlang=en&cc=US"
        url = f"https://www.bing.com/news/search?q={quote_plus(query)}&format=rss{lang}"
        r = fetcher.get(url)
        feed = feedparser.parse(r.body)
        out = []
        for e in feed.entries[:limit]:
            link = e.get("link", "")
            qs = parse_qs(urlparse(link).query)
            real = qs.get("url", [link])[0]
            hint = (e.get("news_source") or "").replace(" on MSN", "").strip() or None
            out.append(RawItem(real, _strip_html(e.get("title", "")), _strip_html(e.get("summary", "")), self.name,
                               hint, _iso(e.get("published")), language, {"feed_url": url, "via": link[:300]}))
        return out


class RSSFeeds(Collector):
    name = "rss"
    description = "Curated RSS feeds (BBC, Al Jazeera, NYT Middle East, BBC Arabic, Al Jazeera Arabic) filtered by query terms"
    FEEDS = {
        "en": ["https://feeds.bbci.co.uk/news/world/middle_east/rss.xml", "https://www.aljazeera.com/xml/rss/all.xml",
               "https://rss.nytimes.com/services/xml/rss/nyt/MiddleEast.xml"],
        "ar": ["https://feeds.bbci.co.uk/arabic/rss.xml",
               "https://www.aljazeera.net/aljazeerarss/a7c186be-1baa-4bd4-9d80-a84db769f779/73d0e1b4-532f-45ef-b135-bfdff8b8cab9"],
    }

    def __init__(self, feeds: list[str] | None = None):
        self.custom = feeds

    def search(self, fetcher, query, language="en", limit=20):
        from ..nlp.text import normalize_arabic

        terms = [normalize_arabic(t.lower()) for t in query.split() if len(t) > 2]
        feeds = self.custom or self.FEEDS.get(language, []) + (self.FEEDS["en"] if language == "ar" else [])
        out = []
        for f in feeds:
            try:
                r = fetcher.get(f)
            except Exception as e:
                log.warning("rss feed failed %s: %s", f, e)
                continue
            for e in feedparser.parse(r.body).entries:
                title, summ = _strip_html(e.get("title", "")), _strip_html(e.get("summary", ""))
                hay = normalize_arabic(f"{title} {summ}".lower())
                score = sum(1 for t in terms if t in hay)
                if terms and score == 0:
                    continue
                out.append(RawItem(e.get("link", ""), title, summ, self.name, None, _iso(e.get("published") or e.get("updated")),
                                   None, {"feed_url": f, "match_score": score}))
        out.sort(key=lambda i: -i.meta.get("match_score", 0))
        return out[:limit]


class Wikipedia(Collector):
    name = "wikipedia"
    description = "Wikipedia search API — background/reference context only (tertiary source, grade D)"
    requires = ["KOSINT_CONTACT"]

    def available(self):
        c = get_settings().kosint_contact
        return (bool(c), "ready" if c else "inactive: Wikimedia UA policy requires KOSINT_CONTACT (URL or email)")

    def search(self, fetcher, query, language="en", limit=3):
        if not self.available()[0]:
            raise RuntimeError(self.available()[1])
        host = "ar.wikipedia.org" if language == "ar" else "en.wikipedia.org"
        url = f"https://{host}/w/api.php?action=query&list=search&srsearch={quote_plus(query)}&format=json&srlimit={limit}"
        data = __import__("json").loads(fetcher.get(url, check_robots=False).body)  # API endpoint; robots.txt targets crawlers of /wiki
        out = []
        for hit in data.get("query", {}).get("search", [])[:limit]:
            title = hit["title"]
            ex = fetcher.get(f"https://{host}/w/api.php?action=query&prop=extracts|info&inprop=url&explaintext=1&exintro=0&exchars=6000&titles={quote_plus(title)}&format=json", check_robots=False)
            pages = __import__("json").loads(ex.body).get("query", {}).get("pages", {})
            for p in pages.values():
                out.append(RawItem(p.get("fullurl", f"https://{host}/wiki/{quote_plus(title)}"), title, p.get("extract", ""), self.name,
                                   "Wikipedia", _iso(p.get("touched")), language, {"full_text_from_api": True, "date_is_last_edit": True}))
        return out


class GDELT(Collector):
    name = "gdelt"
    description = "GDELT DOC 2.0 article search (no key; frequently rate-limited — retries with backoff)"

    def available(self):
        return (get_settings().kosint_enable_gdelt, "enabled" if get_settings().kosint_enable_gdelt else "disabled via KOSINT_ENABLE_GDELT")

    def search(self, fetcher, query, language="en", limit=20):
        lang = " sourcelang:arabic" if language == "ar" else ""
        url = f"https://api.gdeltproject.org/api/v2/doc/doc?query={quote_plus(query + lang)}&mode=artlist&format=json&maxrecords={limit}&sort=datedesc"
        import json

        for attempt in range(2):
            r = fetcher.get(url, check_robots=False)
            if r.status == 429:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status != 200:
                raise RuntimeError(f"GDELT HTTP {r.status}")
            try:
                arts = json.loads(r.body).get("articles", [])
            except ValueError as e:
                raise RuntimeError("GDELT returned non-JSON") from e
            out = []
            for a in arts[:limit]:
                sd = a.get("seendate", "")
                pub = None
                if len(sd) >= 15:
                    pub = f"{sd[0:4]}-{sd[4:6]}-{sd[6:8]}T{sd[9:11]}:{sd[11:13]}:{sd[13:15]}+00:00"
                out.append(RawItem(a.get("url", ""), a.get("title", ""), "", self.name, a.get("domain"), pub, None,
                                   {"gdelt_seendate_is_not_publication_date": True, "sourcecountry": a.get("sourcecountry")}))
            return out
        raise RuntimeError("GDELT rate-limited (HTTP 429)")


class BraveSearch(Collector):
    name = "brave"
    description = "Brave Search API web results — requires BRAVE_API_KEY"
    requires = ["BRAVE_API_KEY"]

    def available(self):
        return (bool(get_settings().brave_api_key), "ready" if get_settings().brave_api_key else "inactive: set BRAVE_API_KEY")

    def search(self, fetcher, query, language="en", limit=20):
        import httpx

        key = get_settings().brave_api_key
        if not key:
            raise RuntimeError("BRAVE_API_KEY not set")
        r = httpx.get("https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": min(limit, 20), "search_lang": language},
                      headers={"X-Subscription-Token": key, "Accept": "application/json"}, timeout=15)
        r.raise_for_status()
        return [RawItem(w["url"], w.get("title", ""), _strip_html(w.get("description", "")), self.name, None, None, language)
                for w in r.json().get("web", {}).get("results", [])]


class DDGNews(Collector):
    name = "ddgs"
    description = "DuckDuckGo/metasearch news via the open-source `ddgs` library (news verified; web text search often returns no results)"

    def available(self):
        try:
            import ddgs  # noqa: F401

            return True, "ready"
        except ImportError:
            return False, "inactive: pip install ddgs"

    def search(self, fetcher, query, language="en", limit=20):
        from ddgs import DDGS

        region = "xa-ar" if language == "ar" else "us-en"
        res = DDGS(timeout=15).news(query, region=region, max_results=limit)
        return [RawItem(r.get("url", ""), r.get("title", ""), r.get("body", ""), self.name,
                        (r.get("source") or "").replace(" on MSN", "") or None, _iso(r.get("date")), language) for r in res]


class SearXNG(Collector):
    name = "searxng"
    description = "Self-hosted SearXNG metasearch (JSON API) — set KOSINT_SEARXNG_URL"
    requires = ["KOSINT_SEARXNG_URL"]

    def available(self):
        u = get_settings().kosint_searxng_url
        return (bool(u), "ready" if u else "inactive: set KOSINT_SEARXNG_URL to your SearXNG instance")

    def search(self, fetcher, query, language="en", limit=20):
        import json

        base = get_settings().kosint_searxng_url.rstrip("/")
        r = fetcher.get(f"{base}/search?q={quote_plus(query)}&format=json&language={language}", check_robots=False)
        data = json.loads(r.body)
        return [RawItem(x.get("url", ""), x.get("title", ""), x.get("content", ""), self.name, None, _iso(x.get("publishedDate")), language)
                for x in data.get("results", [])[:limit]]


COLLECTORS: dict[str, Collector] = {c.name: c for c in (BingNewsRSS(), RSSFeeds(), DDGNews(), GDELT(), Wikipedia(), BraveSearch(), SearXNG())}
DEFAULT_COLLECTORS = ["bing_news", "rss", "ddgs", "gdelt", "wikipedia"]


def collector_status() -> list[dict]:
    out = []
    for c in COLLECTORS.values():
        ok, msg = c.available()
        out.append({"name": c.name, "description": c.description, "active": ok, "status": msg, "requires": c.requires})
    out.append({"name": "google_news_rss", "description": "Google News RSS", "active": False,
                "status": "not used: news.google.com/robots.txt disallows /rss for generic agents", "requires": []})
    return out


__all__ = ["RawItem", "COLLECTORS", "DEFAULT_COLLECTORS", "collector_status", "RobotsDisallowed"]
