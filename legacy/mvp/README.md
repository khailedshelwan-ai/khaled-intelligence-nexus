# KHALED STRATEGIC OSINT — Intelligence Platform (MVP)

**منصة خالد للاستخبارات الاستراتيجية مفتوحة المصدر**: a local, self-hosted, multi-agent OSINT platform with bilingual (EN/AR) output. It collects open sources, extracts entities, relationships and events, checks claims across independent origins, runs structured analysis (ACH, risks, red team) and produces a 16-section intelligence report. The report passes automated quality control, which checks citation integrity before release.

> **Evidence integrity first.** Every statement in a report is tagged as one of five categories: **verified fact**, **reported claim**, **contested**, **assessment** or **hypothesis/unknown**. Each one cites `[S#]` sources that were actually retrieved, along with verbatim excerpts. Nothing is invented. A heuristic (non-LLM) assessment never gets higher than LOW confidence.

## Quick start
```bash
cd khaled-osint
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-optional.txt && python -m spacy download en_core_web_sm   # optional English NER
cp .env.example .env            # edit as needed
python -m pytest -q             # 55 tests
bash scripts/start_server.sh    # http://localhost:8077  (log: data/server.log)
```
* **Login:** on first start, an admin token is written to `data/admin_token` (chmod 600). Paste it into the token box in the UI, or open `http://localhost:8077/#token=<token>`. The token is removed from the address bar and stored in localStorage. Alternatively, define `KOSINT_API_KEYS=tok1:admin,tok2:analyst,tok3:viewer`.
* **Live demo:** `python scripts/run_demo.py` creates an investigation through the HTTP API, runs it, waits for it to finish and copies the EN/AR reports to `reports/demo/`.
* **Screenshots:** `python scripts/screenshots.py http://localhost:8077 <inv_id>` uses Playwright with the system Chrome.
* **Sandbox note:** if DNS returns "fake IPs" (an egress proxy, e.g. 198.18.0.0/15), set `KOSINT_EGRESS_ALLOW_CIDRS`. Otherwise the SSRF guard correctly blocks every host. Loopback and link-local addresses stay blocked in all cases.

## Feature status (honest classification)
| Area | Status | Notes |
|---|---|---|
| Orchestrator + 11 agents (research, entity, verification, relationship, timeline, influence, geopolitical, strategic, red team, reporting, QC) | **Implemented & verified** | DAG execution, per-agent run log, critical-failure stop, `needs_review` status |
| Collection: Bing News RSS, curated RSS (BBC, Al Jazeera EN/AR, BBC Arabic, NYT…), ddgs news, GDELT DOC API | **Implemented & verified** (live) | robots.txt per RFC 9309, throttling, size limits, SSRF guard. GDELT often rate-limits (429), and this is reported as a collector issue |
| Full-text extraction (trafilatura + BeautifulSoup fallback) | **Implemented & verified** | Serialised, because concurrent lxml use crashed the process (see DEVLOG) |
| Document ingestion (PDF, DOCX, TXT, MD, CSV, JSON, HTML) | **Implemented & verified** (tests) | |
| Dedup / versioning / origin grouping (hash, rapidfuzz titles, 5-gram shingles, wire attribution) | **Implemented & verified** | |
| Source grading (Admiralty A–F, editable domain table) | **Implemented & verified** | The grades are a methodological prior, not ground truth |
| Claim verification (≥2 independent origins incl. A/B grade, or ≥3; 2-day window; numeric and denial conflicts) | **Implemented & verified** | Contradiction detection is heuristic and flags items for analyst review |
| Entity extraction: gazetteer (EN/AR) + spaCy `en_core_web_sm` + heuristics | **Implemented & verified** | No statistical Arabic NER (see limitations) |
| Relationships (CAMEO/Goldstein-style lexicon, modality → POTENTIAL_*, co-occurrence kept separate) + networkx metrics | **Implemented & verified** | Rule-based, so coverage is limited |
| Timeline (explicit EN/AR dates, relative weekdays, publication-date proxy flagged) | **Implemented & verified** | |
| Narrative/influence (TF-IDF clusters, framing by source affiliation) | **Implemented, not fully verified** | Works, but its analytic value is modest without an LLM |
| ACH, risk matrix, scenarios, indicators | **Implemented & verified** (mechanics) | Heuristic scoring, capped at LOW confidence |
| Red team (counter-searches, origin concentration, perspective gaps, downgrades) | **Implemented & verified** | |
| Reports: 16 sections, EN + AR (RTL), MD/HTML/DOCX/PDF | **Implemented & verified** | PDF is rendered with headless Chrome |
| QC gate (citations, verbatim excerpts, URLs, sections, labels) → approval | **Implemented & verified** | |
| Hybrid search (SQLite FTS5 + hashed char-n-gram vectors, RRF) | **Implemented & verified** | |
| Dashboard (14 sections, EN/AR, graph, map, timeline, approvals) | **Implemented & verified** | See `screenshots/` |
| Security: token RBAC, rate limiting, SSRF guard, prompt-injection flags, CSP, escaping | **Implemented & verified** (tests) | Not externally pen-tested |
| LLM layer (xAI / OpenAI-compatible / Anthropic) with citation validation | **Implemented, not verified live** | No API key in the build environment. Mocked in tests |
| Pivots: Wayback, RDAP | **Implemented & verified** (live) | |
| Pivots: Wikidata, Wikipedia collector | **Adapter (needs `KOSINT_CONTACT`)** | Wikimedia returns 403 without a contact User-Agent |
| Pivots: crt.sh | **Implemented, not verified** | Returned 502 / timeouts during the build |
| Pivots: DNS | **Implemented, not verified** | Sandbox DNS returns fake IPs |
| Brave Search, SearXNG collectors | **Adapter-only** | `BRAVE_API_KEY`, `KOSINT_SEARXNG_URL` |
| Google News RSS | **Not used** | robots.txt disallows `/rss` |
| Satellite imagery, social platforms (X, Telegram), paid feeds, scheduled monitoring, multi-user SSO | **Planned** | |
| Dockerfile | **Planned** | Not written or verified |

## Configuration (activation)
Every variable is documented in `.env.example`. The main ones:
* LLM: `XAI_API_KEY` (default model grok-4), `OPENAI_API_KEY` (+ `OPENAI_BASE_URL` for any OpenAI-compatible endpoint), `ANTHROPIC_API_KEY`, `KOSINT_LLM_PROVIDER`, `KOSINT_LLM_MODEL`. With no key, the platform runs fully rule-based.
* Collectors: `BRAVE_API_KEY`, `KOSINT_SEARXNG_URL`, `KOSINT_CONTACT` (Wikipedia/Wikidata), `KOSINT_ENABLE_GDELT`.
* Security: `KOSINT_API_KEYS`, `KOSINT_RATE_LIMIT_PER_MIN`, `KOSINT_EGRESS_ALLOW_CIDRS`, `KOSINT_RESPECT_ROBOTS`.

The settings page and `/api/settings` show only whether each key is present. Secret values are never shown.

## Open-source tool integration
| Tool | Use | Status |
|---|---|---|
| trafilatura 2.3 | article extraction | verified |
| spaCy 3.8 + en_core_web_sm | English NER | verified |
| rapidfuzz | fuzzy title / entity dedup | verified |
| networkx | graph metrics (degree, betweenness, communities) | verified |
| feedparser | RSS/Atom | verified |
| ddgs | news search (Bing/Yahoo backends) | verified for news; text search failed in the sandbox |
| GDELT DOC 2.0 | global news events | verified, but often 429 |
| Wayback CDX API | archive lookup | verified |
| RDAP (rdap.org) | WHOIS-equivalent | verified |
| Wikidata / Wikipedia | entity facts | adapter (needs `KOSINT_CONTACT`) |
| crt.sh, dnspython | certificate / DNS pivots | implemented, unverified here |
| scikit-learn, scipy | TF-IDF, clustering, hashing vectors | verified |
| Playwright + Chrome | screenshots; Chrome is also used for PDF output | verified |
| langdetect | — | installed but not used; the built-in EN/AR script detector is sufficient |

## Known limitations
* Arabic NER relies on a gazetteer plus title heuristics only. There is no statistical model (CAMeL Tools / Stanza are the next step).
* Relation extraction is rule-based. Coordinated subjects ("U.S. and Israel struck…") attach only to the nearest subject.
* Pages that need JavaScript (e.g. MSN) or sit behind a paywall (e.g. Reuters 401) are kept as snippets only and labelled that way.
* Contradiction detection is lexical/numeric. It flags items for review and is not an adjudication.
* Some extracted Arabic text contains site breadcrumbs.
* Single-process SQLite. Fine for one analyst, but not for a team deployment.
* Screenshot artefact: on full-page captures, the fixed sidebar appears shorter than the page.

## Ethics & legal
The platform is for open-source research only. It respects robots.txt, identifies itself in its User-Agent, throttles requests per host, and does no login or paywall circumvention. It does not collect personal data beyond what appears in published news. Analysts remain responsible for their conclusions. The reports state that their assessments are machine-generated aids.
