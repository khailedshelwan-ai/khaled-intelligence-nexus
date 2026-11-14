"""Transparent source-reliability methodology (NATO Admiralty-style source grade).

Grade  Meaning (source reliability, NOT truth of a specific item)
  A    Completely reliable — established wire service with strong correction record
  B    Usually reliable — major outlet with editorial standards / corrections policy
  C    Fairly reliable — outlet with known editorial alignment or state affiliation;
       usable but corroborate; authoritative only for the positions it represents
  D    Not usually reliable — partisan/low-transparency or tertiary/user-edited
  E    Unreliable — documented fabrication history
  F    Reliability cannot be judged — unknown publisher (default)
Official government/IGO sources are typed 'official': authoritative for the issuing
body's stated position, NOT independent verification of contested facts.

This table is an editable default for analysts, not an authoritative ranking.
"""
from __future__ import annotations

from urllib.parse import urlparse

# domain suffix -> (publisher, source_type, grade, state_affiliation or None)
DOMAINS: dict[str, tuple[str, str, str, str | None]] = {
    "reuters.com": ("Reuters", "wire", "A", None),
    "apnews.com": ("Associated Press", "wire", "A", None),
    "afp.com": ("AFP", "wire", "A", None),
    "bbc.co.uk": ("BBC", "news", "B", "UK public broadcaster"),
    "bbc.com": ("BBC", "news", "B", "UK public broadcaster"),
    "nytimes.com": ("The New York Times", "news", "B", None),
    "washingtonpost.com": ("The Washington Post", "news", "B", None),
    "wsj.com": ("The Wall Street Journal", "news", "B", None),
    "ft.com": ("Financial Times", "news", "B", None),
    "theguardian.com": ("The Guardian", "news", "B", None),
    "bloomberg.com": ("Bloomberg", "news", "B", None),
    "economist.com": ("The Economist", "news", "B", None),
    "cnn.com": ("CNN", "news", "B", None),
    "npr.org": ("NPR", "news", "B", None),
    "axios.com": ("Axios", "news", "B", None),
    "politico.com": ("Politico", "news", "B", None),
    "cnbc.com": ("CNBC", "news", "B", None),
    "aljazeera.com": ("Al Jazeera English", "news", "C", "Qatar state-funded"),
    "aljazeera.net": ("Al Jazeera Arabic", "news", "C", "Qatar state-funded"),
    "alarabiya.net": ("Al Arabiya", "news", "C", "Saudi-owned"),
    "arabnews.com": ("Arab News", "news", "C", "Saudi-owned"),
    "thenationalnews.com": ("The National", "news", "C", "UAE state-linked"),
    "aawsat.com": ("Asharq Al-Awsat", "news", "C", "Saudi-owned"),
    "timesofisrael.com": ("The Times of Israel", "news", "B", None),
    "haaretz.com": ("Haaretz", "news", "B", None),
    "jpost.com": ("The Jerusalem Post", "news", "C", None),
    "presstv.ir": ("Press TV", "news", "D", "Iran state media"),
    "tasnimnews.com": ("Tasnim News Agency", "news", "C", "IRGC-affiliated"),
    "irna.ir": ("IRNA", "official", "C", "Iran state news agency"),
    "presstv.com": ("Press TV", "news", "D", "Iran state media"),
    "tehrantimes.com": ("Tehran Times", "news", "C", "Iran state-aligned"),
    "rt.com": ("RT", "news", "D", "Russia state media"),
    "tass.com": ("TASS", "news", "C", "Russia state news agency"),
    "globaltimes.cn": ("Global Times", "news", "D", "China state media"),
    "xinhuanet.com": ("Xinhua", "news", "C", "China state news agency"),
    "spa.gov.sa": ("Saudi Press Agency", "official", "C", "Saudi state news agency"),
    "wam.ae": ("WAM", "official", "C", "UAE state news agency"),
    "state.gov": ("US Department of State", "official", "B", "US government"),
    "whitehouse.gov": ("The White House", "official", "B", "US government"),
    "defense.gov": ("US Department of Defense", "official", "B", "US government"),
    "war.gov": ("US Department of War", "official", "B", "US government"),
    "treasury.gov": ("US Treasury", "official", "B", "US government"),
    "un.org": ("United Nations", "official", "B", None),
    "iaea.org": ("IAEA", "official", "B", None),
    "crisisgroup.org": ("International Crisis Group", "think_tank", "B", None),
    "csis.org": ("CSIS", "think_tank", "B", None),
    "brookings.edu": ("Brookings", "think_tank", "B", None),
    "chathamhouse.org": ("Chatham House", "think_tank", "B", None),
    "carnegieendowment.org": ("Carnegie Endowment", "think_tank", "B", None),
    "washingtoninstitute.org": ("Washington Institute", "think_tank", "B", None),
    "cfr.org": ("Council on Foreign Relations", "think_tank", "B", None),
    "atlanticcouncil.org": ("Atlantic Council", "think_tank", "B", None),
    "rand.org": ("RAND", "think_tank", "B", None),
    "wikipedia.org": ("Wikipedia", "reference", "D", None),
    "msn.com": ("MSN (aggregator)", "aggregator", "F", None),
    "yahoo.com": ("Yahoo (aggregator)", "aggregator", "F", None),
}

GRADE_WEIGHT = {"A": 1.0, "B": 0.8, "C": 0.55, "D": 0.3, "E": 0.1, "F": 0.35}


def domain_of(url: str | None) -> str:
    if not url:
        return ""
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def classify(url: str | None, publisher_hint: str | None = None) -> dict:
    d = domain_of(url)
    for suffix, (pub, typ, grade, aff) in DOMAINS.items():
        if d == suffix or d.endswith("." + suffix):
            return {"domain": d, "publisher": pub, "source_type": typ, "reliability": grade, "state_affiliation": aff}
    if publisher_hint:
        for suffix, (pub, typ, grade, aff) in DOMAINS.items():
            if pub.lower() == publisher_hint.strip().lower():
                return {"domain": d, "publisher": pub, "source_type": typ, "reliability": grade, "state_affiliation": aff}
    typ = "official" if d.endswith((".gov", ".gov.sa", ".gov.uk", ".gov.ae", ".mil", ".int")) else "unknown"
    return {"domain": d, "publisher": publisher_hint or d or "unknown", "source_type": typ,
            "reliability": "C" if typ == "official" else "F", "state_affiliation": "government" if typ == "official" else None}


def methodology() -> dict:
    return {"grades": {k: v for k, v in [
        ("A", "Completely reliable (established wire service)"),
        ("B", "Usually reliable (major outlet with corrections policy / official primary source)"),
        ("C", "Fairly reliable (state-affiliated or editorially aligned; corroborate)"),
        ("D", "Not usually reliable (partisan state media, tertiary/user-edited)"),
        ("E", "Unreliable (documented fabrication)"),
        ("F", "Cannot be judged (unknown publisher or aggregator)")]},
        "notes": __doc__, "domains": {k: {"publisher": v[0], "type": v[1], "grade": v[2], "affiliation": v[3]} for k, v in DOMAINS.items()}}
