"""Collector adapters. Each returns `RawItem`s with provenance; none fabricates content.

Status of each adapter is reported by `collector_status()` and shown in Settings.
"""
from __future__ import annotations

import json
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


LAST_ERROR: dict[str, str] = {}


def note_collector(name: str, err: str | None) -> None:
    if err:
        LAST_ERROR[name] = err[:240]
    else:
        LAST_ERROR.pop(name, None)


def countries_in_query(query: str) -> list[dict]:
    from ..nlp.gazetteer import COUNTRIES

    q = query.lower()
    found, seen = [], set()
    for name, _typ, iso, _lat, _lon, aliases in COUNTRIES:
        if not iso or iso in seen:
            continue
        labels = [name, *aliases]
        if any(len(label) >= 4 and label.lower() in q for label in labels):
            found.append({"name": name, "iso": iso})
            seen.add(iso)
    return found


class WorldBank(Collector):
    name = "worldbank"
    description = "World Bank Open Data API (public indicators). Statistics are not evidence of intent or coordination."

    def search(self, fetcher, query, language="en", limit=5):
        out = []
        for c in countries_in_query(query)[:2]:
            url = f"https://api.worldbank.org/v2/country/{c['iso']}/indicator/NY.GDP.MKTP.CD?format=json&per_page=6&mrv=6"
            try:
                data = json.loads(fetcher.get(url, check_robots=False).body)
            except Exception as e:
                note_collector(self.name, f"{e.__class__.__name__}: {e}")
                continue
            rows = data[1] if isinstance(data, list) and len(data) > 1 and data[1] else []
            lines = [f"{r.get('date')}: {r.get('value')} current US$ — {r.get('country', {}).get('value')}"
                     for r in rows if r and r.get("value") is not None]
            if not lines:
                continue
            text = ("World Bank Open Data. Indicator NY.GDP.MKTP.CD (GDP, current US$).\n" + "\n".join(lines)
                    + "\nThis is an official statistical series. It does not establish political intent, coordination, or attribution.")
            out.append(RawItem(url, f"World Bank GDP (current US$) — {c['name']}", text, self.name, "World Bank", None, "en",
                               {"full_text_from_api": True, "indicator": "NY.GDP.MKTP.CD", "country": c["iso"]}))
        if out:
            note_collector(self.name, None)
        return out[:limit]


class IMFData(Collector):
    name = "imf"
    description = "IMF Data Services JSON API (public macroeconomic series)."

    def search(self, fetcher, query, language="en", limit=5):
        out = []
        for c in countries_in_query(query)[:2]:
            url = f"http://dataservices.imf.org/REST/SDMX_JSON.svc/CompactData/IFS/A.{c['iso']}.PCPI_IX"
            try:
                data = json.loads(fetcher.get(url, check_robots=False).body)
                series = data.get("CompactData", {}).get("DataSet", {}).get("Series") or {}
                obs = series.get("Obs", []) if isinstance(series, dict) else []
                if isinstance(obs, dict):
                    obs = [obs]
            except Exception as e:
                note_collector(self.name, f"{e.__class__.__name__}: {e}")
                continue
            lines = [f"{o.get('@TIME_PERIOD')}: {o.get('@OBS_VALUE')}" for o in obs[-6:] if o.get("@OBS_VALUE")]
            if not lines:
                continue
            text = (f"IMF IFS annual consumer price index (PCPI_IX) for {c['name']} ({c['iso']}).\n" + "\n".join(lines)
                    + "\nA price index is not evidence of coordination, attribution, or intent.")
            out.append(RawItem(url, f"IMF CPI index — {c['name']}", text, self.name, "International Monetary Fund", None, "en",
                               {"full_text_from_api": True, "series": "IFS.PCPI_IX", "country": c["iso"]}))
        if out:
            note_collector(self.name, None)
        return out[:limit]


class SecEdgar(Collector):
    name = "sec_edgar"
    description = "SEC EDGAR full-text search of public filings. Requires a contact User-Agent (SEC fair-access policy)."
    requires = ["SEC_EDGAR_USER_AGENT"]

    def available(self):
        ua = get_settings().sec_edgar_user_agent
        return (bool(ua), "ready" if ua else "needs credential: set SEC_EDGAR_USER_AGENT to 'Name email@domain'")

    def search(self, fetcher, query, language="en", limit=5):
        ua = get_settings().sec_edgar_user_agent
        if not ua:
            raise RuntimeError("SEC_EDGAR_USER_AGENT is not set")
        url = "https://efts.sec.gov/LATEST/search-index?q=" + quote_plus(query) + "&forms=8-K,10-K,10-Q&dateRange=all"
        r = fetcher.get(url, check_robots=False, headers={"User-Agent": ua, "Accept": "application/json"})
        if r.status >= 400:
            raise RuntimeError(f"SEC EDGAR HTTP {r.status}")
        hits = json.loads(r.body).get("hits", {}).get("hits", [])[:limit]
        out = []
        for h in hits:
            src = h.get("_source") or {}
            names = ", ".join(src.get("display_names") or [])[:200]
            cik = (src.get("ciks") or [""])[0]
            adsh = src.get("adsh") or ""
            filing = f"https://www.sec.gov/Archives/edgar/data/{str(cik).lstrip('0')}/{adsh.replace('-', '')}/{adsh}-index.html" if cik and adsh else "https://www.sec.gov/edgar/search/"
            text = (f"SEC EDGAR filing. {names}. Form {src.get('form')} filed {src.get('file_date')}. "
                    f"Period ending {src.get('period_ending')}.\n"
                    "This is the registrant's own public disclosure. It is not evidence of coordination with other actors.")
            out.append(RawItem(filing, f"SEC {src.get('form') or 'filing'} — {names[:120]}", text, self.name, "SEC EDGAR",
                               _iso(src.get("file_date")), "en", {"full_text_from_api": True}))
        note_collector(self.name, None)
        return out


class Nominatim(Collector):
    name = "nominatim"
    description = "OpenStreetMap Nominatim geocoding (max 1 request/second, identifying User-Agent). Place reference only."
    requires = ["KOSINT_CONTACT"]

    def available(self):
        ok = bool(get_settings().kosint_contact)
        return ok, "ready" if ok else "needs credential: set KOSINT_CONTACT (email or URL) for the Nominatim User-Agent"

    def search(self, fetcher, query, language="en", limit=1):
        if not self.available()[0]:
            raise RuntimeError(self.available()[1])
        time.sleep(1.1)
        url = "https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=" + quote_plus(query)
        r = fetcher.get(url, check_robots=True, headers={"Accept": "application/json", "User-Agent": get_settings().user_agent})
        if r.status >= 400:
            raise RuntimeError(f"Nominatim HTTP {r.status}")
        data = json.loads(r.body)
        if not data:
            return []
        p = data[0]
        text = (f"OpenStreetMap Nominatim geocode. Display name: {p.get('display_name')}. "
                f"Latitude {p.get('lat')}, longitude {p.get('lon')}. Class {p.get('class')}/{p.get('type')}. "
                "This is a place reference only. Coordinates are not evidence of events, intent, or coordination.")
        note_collector(self.name, None)
        return [RawItem(p.get("osm_url") or url, p.get("display_name") or query, text, self.name, "OpenStreetMap", None, language,
                        {"full_text_from_api": True, "lat": p.get("lat"), "lon": p.get("lon")})]


class UNNews(RSSFeeds):
    name = "un_news"
    description = "UN News RSS (English and Arabic), filtered by query terms. robots.txt is respected."
    FEEDS = {
        "en": ["https://news.un.org/feed/subscribe/en/news/all/rss.xml"],
        "ar": ["https://news.un.org/feed/subscribe/ar/news/all/rss.xml"],
    }


COLLECTORS: dict[str, Collector] = {c.name: c for c in (
    BingNewsRSS(), RSSFeeds(), DDGNews(), GDELT(), Wikipedia(), BraveSearch(), SearXNG(),
    WorldBank(), IMFData(), SecEdgar(), Nominatim(), UNNews(),
)}
DEFAULT_COLLECTORS = ["bing_news", "rss", "ddgs", "gdelt", "wikipedia"]


def collector_status() -> list[dict]:
    out = []
    for c in COLLECTORS.values():
        ok, msg = c.available()
        err = LAST_ERROR.get(c.name)
        if not ok and c.requires:
            state = "needs_credential"
        elif not ok or err:
            state = "failing"
            if err:
                msg = err
        else:
            state = "active"
        out.append({"name": c.name, "description": c.description, "active": state == "active", "state": state,
                    "status": msg, "requires": c.requires})
    out.append({"name": "google_news_rss", "description": "Google News RSS", "active": False, "state": "failing",
                "status": "not used: news.google.com/robots.txt disallows /rss for generic agents", "requires": []})
    return out


__all__ = ["RawItem", "COLLECTORS", "DEFAULT_COLLECTORS", "collector_status", "RobotsDisallowed"]
