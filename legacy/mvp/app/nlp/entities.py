"""Entity extraction and resolution.

Pipeline (each mention records its `method` for traceability):
  1. gazetteer  — curated EN/AR aliases (high precision, resolves metonyms such as
                  "Tehran" -> Iran, demonyms "Saudi" -> Saudi Arabia).
  2. spacy      — English statistical NER (optional dependency, en_core_web_sm).
  3. heuristic  — title-anchored patterns (EN/AR) when spaCy is unavailable / for Arabic.
Resolution: normalised keys, title stripping, and in-document surname -> full-name merging.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from functools import lru_cache

from .gazetteer import CASE_SENSITIVE, all_entries
from .text import AR_RANGE, norm_key, normalize_arabic

log = logging.getLogger(__name__)


@dataclass
class Mention:
    canonical: str
    type: str
    surface: str
    start: int
    method: str
    iso: str | None = None
    lat: float | None = None
    lon: float | None = None


def _ar_norm_same_len(s: str) -> str:
    # 1:1 char substitutions only, so offsets stay valid
    return s.translate(str.maketrans({"إ": "ا", "أ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"}))


@lru_cache
def _gazetteer():
    by_alias: dict[str, dict] = {}
    en_cs, en_ci, ar = [], [], []
    for e in all_entries():
        for alias in [e["canonical"], *e["aliases"]]:
            if AR_RANGE.search(alias):
                key = _ar_norm_same_len(alias)
                by_alias[key] = e
                ar.append(key)
            elif alias in CASE_SENSITIVE or (len(alias) <= 4 and alias.isupper()):
                by_alias[alias] = e
                en_cs.append(alias)
            else:
                by_alias[alias.lower()] = e
                en_ci.append(alias)

    def alt(items):
        return "|".join(re.escape(a) for a in sorted(set(items), key=len, reverse=True))

    rx_ci = re.compile(r"(?<![\w.])(?:the\s+)?(" + alt(en_ci) + r")(?![\w])", re.IGNORECASE)
    rx_cs = re.compile(r"(?<![\w.])(" + alt(en_cs) + r")(?![\w])")
    rx_ar = re.compile(r"(?<![\u0600-\u06FF])(?:[وفبلك]{1,2})?(" + alt(ar) + r")(?![\u0600-\u06FF])")
    return by_alias, rx_ci, rx_cs, rx_ar


@lru_cache
def _spacy():
    try:
        import spacy

        return spacy.load("en_core_web_sm", disable=["lemmatizer"])
    except Exception as e:  # optional dependency
        log.info("spaCy unavailable (%s); using heuristic NER", e.__class__.__name__)
        return None


def spacy_available() -> bool:
    return _spacy() is not None


TITLES_EN = r"(?:President|Prime Minister|Foreign Minister|Defense Minister|Defence Minister|Minister|Secretary of State|Secretary|Crown Prince|Prince|King|Emir|Sheikh|Supreme Leader|Ayatollah|General|Gen\.|Admiral|Senator|Sen\.|Rep\.|Ambassador|Spokesman|Spokeswoman|Spokesperson|Envoy|Chancellor|Director|Commander)"
_TITLE_RX = re.compile(TITLES_EN + r"\s+((?:[A-Z][a-z'\-]+|bin|bint|al-[A-Z][a-z]+|Al)(?:\s+(?:[A-Z][a-z'\-]+|bin|bint|al-[A-Z][a-z]+|Al)){0,3})")
TITLES_AR = r"(?:الرئيس|رئيس الوزراء|وزير الخارجية|وزير الدفاع|وزير|ولي العهد|الأمير|الملك|الشيخ|المرشد|المرشد الأعلى|السفير|المتحدث باسم [\u0600-\u06FF]+|الجنرال|اللواء|العميد|المبعوث)"
_TITLE_AR_RX = re.compile(r"(?:" + TITLES_AR + r"(?:\s+ال[\u0600-\u06FF]+)?\s+)+((?!ال)[\u0600-\u06FF]{2,}\s+(?:(?:بن|بنت|آل)\s+[\u0600-\u06FF]{2,}|(?!ال)[\u0600-\u06FF]{2,}))")
_STRIP_TITLE = re.compile(r"^(?:" + TITLES_EN + r")\s+")
_AR_STOP = {"في", "من", "على", "إلى", "الى", "عن", "مع", "أن", "إن", "قال", "التي", "الذي", "خلال", "بعد", "قبل", "حول", "اليوم", "أمس"}

_SPACY_TYPES = {"PERSON": "person", "ORG": "organization", "GPE": "location", "LOC": "location", "NORP": None, "FAC": "location"}
_BAD = re.compile(r"^(the|a|an|this|that|monday|tuesday|wednesday|thursday|friday|saturday|sunday|reuters|ap|getty|image|photo|video|live|watch|read more|advertisement)$", re.I)


def extract_mentions(sentence: str) -> list[Mention]:
    by_alias, rx_ci, rx_cs, rx_ar = _gazetteer()
    found: list[Mention] = []
    taken: list[tuple[int, int]] = []

    def add(m: Mention, end: int):
        if any(s < end and m.start < e for s, e in taken):
            return
        taken.append((m.start, end))
        found.append(m)

    def from_entry(e, surface, start, end):
        add(Mention(e["canonical"], e["type"], surface, start, "gazetteer", e["iso"], e["lat"], e["lon"]), end)

    for m in rx_ci.finditer(sentence):
        e = by_alias.get(m.group(1).lower())
        if e:
            from_entry(e, m.group(1), m.start(1), m.end(1))
    for m in rx_cs.finditer(sentence):
        e = by_alias.get(m.group(1))
        if e:
            from_entry(e, m.group(1), m.start(1), m.end(1))
    if AR_RANGE.search(sentence):
        norm = _ar_norm_same_len(sentence)
        for m in rx_ar.finditer(norm):
            e = by_alias.get(m.group(1))
            if e:
                from_entry(e, sentence[m.start(1) : m.end(1)], m.start(1), m.end(1))
        for m in _TITLE_AR_RX.finditer(sentence):
            name = m.group(1).strip()
            words = [w for w in name.split() if w not in _AR_STOP]
            if len(words) >= 2 and not any(w in _AR_STOP for w in name.split()):
                name = " ".join(words[:3])
                add(Mention(name, "person", name, m.start(1), "heuristic_ar_title"), m.start(1) + len(name))
        return found

    nlp = _spacy()
    if nlp is not None:
        for ent in nlp(sentence).ents:
            typ = _SPACY_TYPES.get(ent.label_)
            text = _STRIP_TITLE.sub("", ent.text.strip().strip("'\"’s").strip())
            text = re.sub(r"^the\s+", "", text, flags=re.I)
            if not typ or len(text) < 3 or _BAD.match(text) or not re.search(r"[A-Za-z]", text):
                continue
            if text.lower() in by_alias:
                continue  # gazetteer pass already handles (or it is an alias)
            if typ == "person" and len(text.split()) == 1 and not text[0].isupper():
                continue
            start = sentence.find(text, ent.start_char)
            add(Mention(text, typ, text, max(start, ent.start_char), "spacy"), max(start, ent.start_char) + len(text))
    else:
        for m in _TITLE_RX.finditer(sentence):
            name = m.group(1).strip()
            if name.lower() in by_alias or _BAD.match(name):
                continue
            add(Mention(name, "person", name, m.start(1), "heuristic_title"), m.end(1))
    return found


def resolve_document(mentions: list[Mention]) -> list[Mention]:
    """In-document resolution: map single-token person mentions to a full name seen in the
    same document ("Araghchi" -> "Abbas Araghchi"); unify organisation acronyms."""
    persons = {m.canonical for m in mentions if m.type == "person" and len(m.canonical.split()) >= 2}
    out = []
    for m in mentions:
        if m.type in ("person", "organization", "location") and len(m.canonical.split()) == 1:
            cands = [p for p in persons if p.split()[-1] == m.canonical or p.split()[0] == m.canonical]
            if len(cands) == 1:
                m = Mention(cands[0], "person", m.surface, m.start, m.method + "+doc_resolved")
            elif m.type == "person":
                pass  # keep single token; ambiguous
        out.append(m)
    return out


def entity_key(canonical: str) -> str:
    return norm_key(normalize_arabic(canonical))
