"""Language-aware text utilities (English + Arabic)."""
from __future__ import annotations

import hashlib
import re
import unicodedata

AR_RANGE = re.compile(r"[\u0600-\u06FF]")
_AR_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")


def detect_language(text: str) -> str:
    if not text:
        return "unknown"
    sample = text[:3000]
    ar = len(AR_RANGE.findall(sample))
    latin = len(re.findall(r"[A-Za-z]", sample))
    if ar == 0 and latin == 0:
        return "unknown"
    return "ar" if ar > latin else "en"


def normalize_arabic(s: str) -> str:
    s = _AR_DIACRITICS.sub("", s)
    s = re.sub("[إأآٱ]", "ا", s)
    s = s.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    return s


def norm_key(name: str) -> str:
    """Normalisation key for entity resolution."""
    s = unicodedata.normalize("NFKC", name or "").strip().lower()
    s = normalize_arabic(s)
    s = re.sub(r"^(the|al-|ال)\s*", "", s) if not s.startswith("al-qaeda") else s
    s = re.sub(r"[\"'’`.,()\[\]]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def clean_whitespace(s: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n{3,}", "\n\n", s or "")).strip()


_ABBR = "".join(rf"(?<!\b{a}\.)" for a in ("U.S", "U.N", "U.K", "Mr", "Mrs", "Ms", "Dr", "Gen", "St", "Lt", "Col", "No", "Sen", "Rep", "Gov", "Jan", "Feb", "Aug", "Sept", "Oct", "Nov", "Dec"))
_SENT_SPLIT = re.compile(r"(?<=[.!?؟।])" + _ABBR + r"[\"”’)]?\s+(?=[\"“‘(]?[A-Z0-9\u0600-\u06FF])|\n+")


def split_sentences(text: str, min_len: int = 25, max_len: int = 600) -> list[str]:
    out = []
    for part in _SENT_SPLIT.split(text or ""):
        part = part.strip()
        if min_len <= len(part) <= max_len:
            out.append(part)
        elif len(part) > max_len:  # very long run-on: hard wrap on ; or ،
            out.extend(p.strip() for p in re.split(r"[;؛]\s+", part) if min_len <= len(p.strip()) <= max_len)
    return out


def content_hash(text: str) -> str:
    norm = re.sub(r"\s+", " ", (text or "").strip().lower())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def shingles(text: str, k: int = 5) -> set[str]:
    toks = re.findall(r"\w+", normalize_arabic((text or "").lower()))
    return {" ".join(toks[i : i + k]) for i in range(max(0, len(toks) - k + 1))}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


NEGATION_EN = re.compile(
    r"\b(not|no|never|denied|denies|deny|rejected|rejects|refuted|dismissed|false|without|neither|nor|didn't|won't|isn't|wasn't|hasn't|haven't)\b",
    re.I,
)
NEGATION_AR = re.compile(r"(^|\s)(لا|لم|لن|ليس|ليست|نفى|نفت|ينفي|تنفي|رفض|رفضت|ينفي|غير صحيح|كذب)(\s|$)")


def has_negation(s: str) -> bool:
    return bool(NEGATION_EN.search(s) or NEGATION_AR.search(s))


NUM_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?:\s?(%|percent|million|billion|thousand|ألف|مليون|مليار))?")


def numbers(s: str) -> list[tuple[float, str]]:
    out = []
    for m in NUM_RE.finditer(s or ""):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        if 1900 <= v <= 2100 and not m.group(2):  # likely a year
            continue
        out.append((v, (m.group(2) or "").lower()))
    return out
