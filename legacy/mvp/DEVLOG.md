# Development log (2026-11-14, Asia/Riyadh UTC+3)

1. **Environment assessment.** Python 3.13.5, Node 24, 8 CPU / 15 GB RAM, SQLite 3.46 with FTS5, Chrome present, no LLM keys. Egress goes through a proxy with fake-IP DNS (all hosts → 198.18.0.1).
2. **Foundation** (commit 2203ef1). Config, schema/migrations, security, EN/AR NLP, collectors, pivots, LLM adapter.
3. **Pipeline & API** (b9385ee). 11 agents + orchestrator, reporting + QC, hybrid search, FastAPI.
4. **UI & tests** (6f522a1). 14-section dashboard with EN/AR RTL; 51 tests.
5. **Stability & verification quality** (4fb51d2). Fixed the native crash; added the corroboration window; added the demo script.
6. **Relation precision** (e13615e). Modality → POTENTIAL_*, compound modifiers, forward date references.
7. **Docs, screenshots, packaging** (this commit).

## Issues found and fixed
| Issue | Cause | Fix |
|---|---|---|
| Every fetch blocked | SSRF guard saw fake-IP DNS (198.18/15) as a reserved range | `KOSINT_EGRESS_ALLOW_CIDRS` opt-in allowlist; loopback/link-local stay blocked |
| Wikipedia/Wikidata 403 | Wikimedia UA policy | `KOSINT_CONTACT`; collector inactive without it |
| Google News RSS | robots.txt disallows /rss | excluded, documented |
| robots.txt edge cases | 4xx/5xx semantics | RFC 9309: 4xx = allow, 5xx = disallow |
| Server crash "double free or corruption" (inv #1 marked failed) | concurrent trafilatura/lxml in threads | extraction serialised with a lock; no recurrence in 3 later live runs |
| Duplicate claims | titles repeated in body | sentence dedup |
| Spurious relations ("Iran-backed", "warning", planned strikes) | lexicon too broad | windows, modifiers, modality, narrower lexicon |
| Over-corroboration of different incidents | no time constraint | 2-day window; number-word normalisation |
| Wrong year on forward dates | year rollback | only roll back when >60 days in the future |
| Missed numeric conflicts | unit-less numbers | quantity keyed by counted noun |
| Start script left an old server bound | no stop step | script now stops the previous pid |

## Verification results
* `pytest`: **55 passed** (NLP, security/SSRF/injection/RBAC, store/collectors, full pipeline on synthetic docs, LLM adapter with a fake provider, API).
* Live demo, investigation #4 ("Saudi Arabia Iran Houthis" / "السعودية إيران الحوثيون", ~110 s): 46 sources (8 new, 32 known, 6 KB-linked; 25 full text), 340 entities, 283 claims (12 verified, 267 reported, 4 contested), 193 relationships, 415 events, ACH H3 > H1 > H2, 7 red-team challenges. QC passed for EN and AR. Reports are in `reports/demo/`.
* Manual review of the contested items: the casualty-figure conflict (27 vs 20) is genuine. The Saree item is a denial about a different target, so it is a correct "review" flag rather than a true contradiction. The wording was changed to "possible contradiction".
* UI screenshots (Playwright + Chrome, no JS page errors): `screenshots/`.
