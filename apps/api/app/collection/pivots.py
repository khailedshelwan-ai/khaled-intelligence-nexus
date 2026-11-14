"""OSINT pivots/enrichment for sources and entities.

Each pivot returns structured data with the query URL used (provenance) and never raises
to the caller; failures are reported as {"ok": False, "error": ...}.
  wayback   — Internet Archive availability API (archived snapshot of a URL)
  rdap      — RDAP registration data for a domain (modern WHOIS replacement)
  dns       — A/AAAA/MX/NS/TXT records (dnspython)
  crtsh     — certificate-transparency subdomain discovery (crt.sh; often slow/flaky)
  wikidata  — entity linking (QID, description) via wbsearchentities
"""
from __future__ import annotations

import json
from urllib.parse import quote, quote_plus

import httpx

from ..config import get_settings


def _client():
    return httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": get_settings().user_agent})


def _wrap(name, url, fn):
    try:
        return {"pivot": name, "ok": True, "query_url": url, "data": fn()}
    except Exception as e:  # network/parse errors are data, not crashes
        return {"pivot": name, "ok": False, "query_url": url, "error": f"{e.__class__.__name__}: {str(e)[:200]}"}


def wayback(url: str) -> dict:
    q = f"https://archive.org/wayback/available?url={quote_plus(url)}"

    def run():
        with _client() as c:
            snap = c.get(q).json().get("archived_snapshots", {}).get("closest")
        return {"archived": bool(snap), "snapshot_url": snap.get("url") if snap else None, "timestamp": snap.get("timestamp") if snap else None}

    return _wrap("wayback", q, run)


def rdap(domain: str) -> dict:
    q = f"https://rdap.org/domain/{quote(domain)}"

    def run():
        with _client() as c:
            d = c.get(q).json()
        events = {e.get("eventAction"): e.get("eventDate") for e in d.get("events", [])}
        regs = []
        for ent in d.get("entities", []):
            if "registrar" in ent.get("roles", []):
                for v in (ent.get("vcardArray") or [None, []])[1]:
                    if v[0] == "fn":
                        regs.append(v[3])
        return {"ldhName": d.get("ldhName"), "registrar": regs[:1], "events": events,
                "nameservers": [n.get("ldhName") for n in d.get("nameservers", [])], "status": d.get("status")}

    return _wrap("rdap", q, run)


def dns_records(domain: str) -> dict:
    def run():
        import dns.resolver

        out = {}
        r = dns.resolver.Resolver()
        r.lifetime = 8
        for t in ("A", "AAAA", "MX", "NS", "TXT"):
            try:
                out[t] = [a.to_text() for a in r.resolve(domain, t)]
            except Exception as e:
                out[t] = f"unavailable ({e.__class__.__name__})"
        return out

    return _wrap("dns", f"dns:{domain}", run)


def crtsh(domain: str, limit: int = 50) -> dict:
    q = f"https://crt.sh/?q=%25.{quote(domain)}&output=json"

    def run():
        with httpx.Client(timeout=30, headers={"User-Agent": get_settings().user_agent}) as c:
            r = c.get(q)
            r.raise_for_status()
            names = sorted({n.strip() for row in r.json() for n in row.get("name_value", "").split("\n") if n.strip()})
        return {"subdomains": names[:limit], "total": len(names)}

    return _wrap("crtsh", q, run)


def wikidata(name: str, language: str = "en") -> dict:
    q = f"https://www.wikidata.org/w/api.php?action=wbsearchentities&search={quote_plus(name)}&language={language}&format=json&limit=3"

    def run():
        with _client() as c:
            r = c.get(q)
            r.raise_for_status()
            hits = json.loads(r.text).get("search", [])
        return [{"qid": h.get("id"), "label": h.get("label"), "description": h.get("description"), "url": h.get("concepturi")} for h in hits]

    return _wrap("wikidata", q, run)


PIVOTS = {"wayback": wayback, "rdap": rdap, "dns": dns_records, "crtsh": crtsh, "wikidata": wikidata}
