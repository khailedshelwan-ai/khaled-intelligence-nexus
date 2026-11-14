# Architecture

## Components
```
Browser UI (vanilla JS, vis-network, Leaflet; EN/AR RTL)
        │  Bearer token
FastAPI (app/main.py): auth/RBAC · rate limit · CSP/security headers · REST API
        │
Services ── Orchestrator (app/agents/orchestrator.py, ThreadPoolExecutor(2), approval gate)
        │        └─ 11 agents (DAG, below)
        ├─ Collection (app/collection): collectors · fetcher (robots, SSRF, throttle) · extract · store
        ├─ NLP (app/nlp): language, Arabic normalisation, sentences, gazetteer, spaCy, lexicon, dates, vectors
        ├─ LLM adapter (app/llm): xAI / OpenAI-compatible / Anthropic, optional; citation validation
        ├─ Search (app/search.py): FTS5 + hashed vectors, Reciprocal Rank Fusion
        └─ Reports (app/reports): Markdown → HTML (escaped, RTL) → DOCX (bidi) → PDF (headless Chrome)
SQLite (WAL, FTS5, versioned migrations) in $KOSINT_DATA_DIR/kosint.db
```

## Agent DAG
```
research → entity → verification → relationship → timeline → influence
                                         └───────────────→ geopolitical → strategic → redteam → reporting → quality
```
(`topo_order` resolves declared `depends_on`.) The critical agents are research, verification and reporting. If one of them fails, the run stops and the investigation is marked `failed` with the error. A QC failure marks the investigation `needs_review` and opens a `publish_report` approval. When `require_approval` is set, an `external_collection` approval must be granted before research starts.

| Agent | Input | Output |
|---|---|---|
| research | question (EN/AR), plan incl. counter-search queries | sources (new / known / KB-linked), provenance |
| entity | source text | entities + mentions (method: gazetteer/spacy/heuristic) |
| verification | sentences/claims | claims, claim_evidence, origin groups, epistemic labels |
| relationship | sentences + entities | typed relationships with evidence quotes; CO_MENTIONED kept separate; graph metrics |
| timeline | sentences, dates | events (date precision, also_reported_by), trend shifts |
| influence | documents | narrative clusters, framing by affiliation |
| geopolitical | entities/relations/events | actor profiles, dyads, escalation trend |
| strategic | all above (+ LLM if configured) | ACH, risk matrix, scenarios, indicators |
| redteam | claims/sources | challenges, counter-evidence, downgrades |
| reporting | DB state | 16-section EN/AR reports |
| quality | reports | QC verdict + stats |

## Epistemic model
* **verified_fact**: corroborated by at least 2 independent origin groups that include grade A/B, or by at least 3 groups. All of them must fall within a 2-day window, with no contradiction.
* **contested**: a negation/denial mismatch or a numeric conflict between similar statements, flagged for analyst review.
* **reported_claim**: everything else.
* **assessment / hypothesis**: generated analytically and always labelled. Heuristic confidence is capped at LOW.
* Official sources are treated as authoritative only for that actor's own stated position.

## Data model (001_init.sql)
`investigations`, `sources` (+ `sources_fts`, `source_versions`), `investigation_sources` (provenance: retrieved | knowledge_base), `chunks` (vector blobs), `entities`, `entity_mentions`, `relationships`, `events`, `claims`, `claim_evidence`, `findings`, `agent_runs`, `reports`, `approvals`, `audit_log`.

## API (all `/api/*` except `/api/health` require `Authorization: Bearer <token>`)
| Method | Path | Role |
|---|---|---|
| GET | /api/health | public |
| GET | /api/me, /api/dashboard, /api/investigations, /api/investigations/{id}, …/sources, …/claims, …/entities, …/graph, …/timeline, …/findings, …/map, …/reports, /api/sources/{id}, /api/entities/{id}, /api/reports/{id}/download, /api/search, /api/approvals, /api/settings | viewer |
| POST | /api/investigations, …/{id}/run, …/{id}/upload, …/{id}/reports, /api/pivots | analyst |
| POST | /api/approvals/{id} | analyst/admin |
| DELETE | /api/investigations/{id} | admin |

## Security / threat model
| Threat | Mitigation |
|---|---|
| Unauthorised access | Bearer tokens compared with hmac.compare_digest; roles viewer < analyst < admin; auto-generated admin token file chmod 600 |
| Abuse / DoS | per-token/IP rate limiter; document size cap; collector timeouts |
| SSRF via pivots/URLs | scheme check; resolve and block private, loopback, link-local and reserved ranges; final redirect URL re-checked; explicit CIDR allowlist only for egress proxies |
| Prompt injection in collected content | EN/AR pattern detection (stored as a flag); content wrapped in `<untrusted>`; system guard; LLM output citations validated against retrieved sources |
| XSS via source text | HTML escaping in reports and UI (DOM text nodes); strict CSP |
| Path traversal | report downloads resolved under the reports dir only |
| Secret leakage | keys only from env; `/api/settings` shows presence booleans; tests assert this |
| Fabrication | QC: every [S#] must map to a retrieved source; excerpts must occur verbatim; URLs must match stored provenance |

## Technology decisions
* **SQLite + FTS5** instead of Postgres: zero-ops for a single analyst. Migrations are versioned so moving to Postgres/pgvector later is possible.
* **Hashed char-n-gram vectors** instead of neural embeddings: deterministic, offline, and they work for Arabic morphology. Neural embeddings can be plugged in later.
* **Rule-based core with an optional LLM**: the platform stays reproducible and auditable without keys. The LLM only enriches the analysis and can never become a source.
* **Vanilla JS UI**: no build chain, and the vendored libs work offline (except the map tiles).
