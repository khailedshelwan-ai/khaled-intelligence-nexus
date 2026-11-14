"""Polite HTTP fetching: SSRF guard, robots.txt compliance, per-host throttling,
size limits, and main-content extraction. All fetched content is untrusted data."""
from __future__ import annotations

import logging
import threading
import time
import urllib.robotparser
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx

from ..config import get_settings
from ..security import UnsafeURLError, check_url_safe

log = logging.getLogger(__name__)


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    content_type: str
    body: bytes
    fetched_at: float = field(default_factory=time.time)


class RobotsDisallowed(Exception):
    pass


class Fetcher:
    def __init__(self, min_interval: float = 1.0):
        self.s = get_settings()
        self.min_interval = min_interval
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self.client = httpx.Client(
            timeout=self.s.kosint_http_timeout,
            follow_redirects=True,
            headers={"User-Agent": self.s.user_agent, "Accept-Language": "en,ar;q=0.8"},
            max_redirects=5,
        )

    # -- robots ---------------------------------------------------------
    def allowed(self, url: str) -> bool:
        if not self.s.kosint_respect_robots:
            return True
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.client.get(base + "/robots.txt", timeout=8)
                # RFC 9309: 4xx -> no restrictions; 5xx -> assume complete disallow
                if 400 <= r.status_code < 500:
                    rp = None
                elif r.status_code >= 500:
                    rp.parse(["User-agent: *", "Disallow: /"])
                else:
                    rp.parse(r.text.splitlines())
            except httpx.HTTPError:
                rp = None
            self._robots[base] = rp
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(self.s.kosint_user_agent, url)

    def _throttle(self, host: str) -> None:
        with self._lock:
            wait = self.min_interval - (time.monotonic() - self._last.get(host, 0))
            self._last[host] = time.monotonic() + max(0, wait)
        if wait > 0:
            time.sleep(wait)

    def get(self, url: str, *, check_robots: bool = True, accept: str | None = None, headers: dict | None = None) -> FetchResult:
        check_url_safe(url)
        if check_robots and not self.allowed(url):
            raise RobotsDisallowed(url)
        host = urlparse(url).netloc
        self._throttle(host)
        hdrs = dict(headers or {})
        if accept:
            hdrs["Accept"] = accept
        with self.client.stream("GET", url, headers=hdrs or None) as r:
            # re-validate final URL after redirects (SSRF via redirect)
            check_url_safe(str(r.url))
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf.extend(chunk)
                if len(buf) > self.s.kosint_max_doc_bytes:
                    raise ValueError(f"document exceeds size limit ({self.s.kosint_max_doc_bytes} bytes)")
            return FetchResult(url, str(r.url), r.status_code, r.headers.get("content-type", ""), bytes(buf))

    def close(self):
        self.client.close()


_EXTRACT_LOCK = threading.Lock()


def extract_html(html: str, url: str | None = None) -> dict:
    """Thread-safe wrapper: trafilatura/lxml crashed natively ("double free") when several
    worker threads parsed concurrently, so extraction is serialised; fetching stays parallel."""
    with _EXTRACT_LOCK:
        return _extract_html(html, url)


def _extract_html(html: str, url: str | None = None) -> dict:
    """Main-text + metadata extraction. trafilatura first, BeautifulSoup fallback."""
    meta = {"title": None, "author": None, "date": None, "sitename": None}
    text = ""
    try:
        import trafilatura

        text = trafilatura.extract(html, url=url, include_comments=False, include_tables=False, favor_precision=True) or ""
        md = trafilatura.extract_metadata(html, default_url=url)
        if md:
            meta.update({"title": md.title, "author": md.author, "date": md.date, "sitename": md.sitename})
    except Exception as e:  # pragma: no cover - library edge cases
        log.debug("trafilatura failed: %s", e)
    if len(text) < 200:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "lxml")
        for t in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
            t.decompose()
        paras = [p.get_text(" ", strip=True) for p in soup.find_all(["p", "li", "h1", "h2", "h3"])]
        alt = "\n".join(p for p in paras if len(p) > 40)
        if len(alt) > len(text):
            text = alt
        if not meta["title"] and soup.title:
            meta["title"] = soup.title.get_text(strip=True)
        if not meta["date"]:
            for sel in ("article:published_time", "og:published_time", "datePublished", "pubdate"):
                tag = soup.find("meta", attrs={"property": sel}) or soup.find("meta", attrs={"name": sel}) or soup.find("meta", attrs={"itemprop": sel})
                if tag and tag.get("content"):
                    meta["date"] = tag["content"]
                    break
    return {"text": text, **meta}
