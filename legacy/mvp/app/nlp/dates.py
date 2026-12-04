"""Date extraction anchored to a document's publication date (EN/AR)."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9
AR_MONTHS = {"يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5, "يونيو": 6, "يوليو": 7, "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9, "أكتوبر": 10, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12,
             "كانون الثاني": 1, "شباط": 2, "آذار": 3, "نيسان": 4, "أيار": 5, "حزيران": 6, "تموز": 7, "آب": 8, "أيلول": 9, "تشرين الأول": 10, "تشرين الثاني": 11, "كانون الأول": 12}
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
            "الاثنين": 0, "الإثنين": 0, "الثلاثاء": 1, "الأربعاء": 2, "الاربعاء": 2, "الخميس": 3, "الجمعة": 4, "السبت": 5, "الأحد": 6, "الاحد": 6}

_M = "|".join(sorted(MONTHS, key=len, reverse=True))
RX_MDY = re.compile(rf"\b({_M})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.I)
RX_DMY = re.compile(rf"\b(\d{{1,2}})\s+({_M})\.?(?:,?\s+(\d{{4}}))?\b", re.I)
RX_ISO = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
_AM = "|".join(sorted(AR_MONTHS, key=len, reverse=True))
RX_AR = re.compile(rf"(\d{{1,2}})\s*(?:من\s+)?({_AM})(?:\s+(?:الماضي|الجاري)?\s*(\d{{4}}))?")
RX_WD = re.compile(r"\b(?:on|last|this)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)
RX_WD_AR = re.compile(r"(?:يوم|مساء|صباح|ليلة)\s+(?:أمس\s+)?(الاثنين|الإثنين|الثلاثاء|الأربعاء|الاربعاء|الخميس|الجمعة|السبت|الأحد|الاحد)")
RX_REL = re.compile(r"\b(yesterday|today|tonight|earlier today)\b|(أمس|اليوم|الليلة)", re.I)


def parse_iso(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _safe(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def extract_event_date(sentence: str, published: str | None) -> tuple[str | None, str]:
    """Return (ISO date or None, precision). Precision: day | publication_proxy | unknown.
    Dates without a year take the publication year (or previous year if that would be in the future)."""
    pub = parse_iso(published)
    ref_year = pub.year if pub else None

    def fix_year(y, m, d):
        if y:
            return _safe(int(y), m, d)
        if not ref_year:
            return None
        cand = _safe(ref_year, m, d)
        # forward references ("after the Nov. 3 elections") are common; only roll back a year
        # when the date would be implausibly far in the future relative to publication
        if cand and pub and cand > pub + timedelta(days=60):
            cand = _safe(ref_year - 1, m, d)
        return cand

    m = RX_ISO.search(sentence)
    if m:
        d = _safe(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            return d.isoformat(), "day"
    m = RX_MDY.search(sentence)
    if m:
        d = fix_year(m.group(3), MONTHS[m.group(1).lower().rstrip(".")], int(m.group(2)))
        if d:
            return d.isoformat(), "day"
    m = RX_DMY.search(sentence)
    if m:
        d = fix_year(m.group(3), MONTHS[m.group(2).lower().rstrip(".")], int(m.group(1)))
        if d:
            return d.isoformat(), "day"
    m = RX_AR.search(sentence)
    if m:
        d = fix_year(m.group(3), AR_MONTHS[m.group(2)], int(m.group(1)))
        if d:
            return d.isoformat(), "day"
    if pub:
        m = RX_WD.search(sentence) or RX_WD_AR.search(sentence)
        if m:
            wd = WEEKDAYS[m.group(1).lower()]
            delta = (pub.weekday() - wd) % 7
            return (pub - timedelta(days=delta)).isoformat(), "day"
        m = RX_REL.search(sentence)
        if m:
            w = (m.group(0) or "").lower()
            return (pub - timedelta(days=1) if w in ("yesterday", "أمس") else pub).isoformat(), "day"
        return pub.isoformat(), "publication_proxy"
    return None, "unknown"
