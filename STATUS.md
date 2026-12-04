# STATUS

Phase 1 of KHALED INTELLIGENCE NEXUS, checked on this machine on 14 November 2026.

## Completed

- Restored the v0.1 MVP from `mvp-baseline.tgz.b64` into `legacy/mvp` as plain files and deleted the archive.
- Ported that core into `apps/api` on PostgreSQL 16 + pgvector 0.6, with SQLAlchemy/Alembic, without rewriting the agents, the Admiralty grades, or the origin-clustering rules.
- Added the evidence-collection and geoeconomic agents. The orchestrator runs independent DAG waves in parallel on Postgres and keeps the human approval gates.
- Added World Bank, IMF, SEC EDGAR, UN News, and Nominatim adapters. Each reports `active`, `needs_credential`, or `failing` on `GET /api/integrations`.
- LLM adapter stays provider-agnostic (xAI, then OpenAI-compatible, then Anthropic) and drops sentences that cite source ids the investigation does not hold. No key means the rule-based path.
- Supabase Auth JWT verification (HS256, role from `app_metadata`) plus local bearer tokens. Roles: viewer, analyst, admin.
- Tables: investigations, entities, sources, documents, claims, claim evidence (with excerpt, published_at, collected_at, provenance, verification status, confidence, and contradicting stance), relationships, events, hypotheses, assessments, alerts, watchlists, approvals, append-only `audit_log`.
- Arabic-first Next.js app, RTL by default, English toggle, mobile layout. Wired pages: dashboard, new investigation, live run, evidence ledger, knowledge graph, reports, approvals, integrations, audit. The other pages (agents, entities, narratives, radar, scenarios, watchlists, alerts, map) read the same API.
- `supabase/migrations` (schema + RLS), root and `apps/api` Docker/Fly files, `apps/web/vercel.json`, GitHub Actions CI, `.env.example` files.

## Verified on this machine

| Check | Result |
|---|---|
| Legacy MVP pytest (`legacy/mvp`) | **55 passed** |
| Phase 1 pytest (`apps/api`) against PostgreSQL 16.15 + pgvector 0.6.0 | **61 passed** |
| `alembic upgrade head` on database `kin` | succeeded (schema already present, revision stamped) |
| `next lint`, `tsc --noEmit`, `next build` | clean. Build emitted 19 routes |
| Live API investigation | id 1, query "Saudi Arabia Iran Houthis Red Sea", status `completed`, all 13 agents `succeeded` |
| Persisted from that run | 10 sources, 51 claims, 4 evidence links, 2 verified facts, 39 entities, 89 events, 75 relationships, 19 graph nodes, 10 documents, 3 hypotheses |
| Reports | English and Arabic, both `qc_status=passed`, Arabic markdown 42,256 characters. The Arabic HTML was opened in the web app and shows `[S1]` citations |
| Origin clustering on that run | Reuters and a Yahoo copy share `wire:reuters` (8 origin groups across 10 sources) |
| Direct collector probe, not stored in the investigation | World Bank returned a GDP series for Iran. UN News returned one Gulf item. IMF IFS `PCPI_IX` returned no observations for Saudi Arabia or Iran |
| Web behaviour | Playwright + system Chrome. Login token, Arabic UI, English toggle (`dir=ltr`), evidence cards, React Flow graph, report HTML, approvals queue, integrations states |
| Screenshots | `/opt/cursor/artifacts/` — dashboard, new investigation, live investigation, evidence, graph, reports, approvals, integrations, audit, each at 390×844 and 1280×800, plus `dashboard-en-desktop.png` |

The legacy 55 were run with a temporary `PATH` wrapper because Chrome on this VM writes the PDF and then does not exit, which made the stock `subprocess.run` hit its timeout and poison later tests. The ported exporter stops Chrome once the PDF file is on disk. Re-running the ported suite does not need that wrapper: 61 passed in about 11 seconds, including report generation.

`GET /api/health` on the live process returned `{"status":"ok","version":"0.2.0","sources":10,"database":"postgres","pgvector":"0.6.0"}`.

## Not verified

- The Docker image was not built. `docker` is not installed here. `Dockerfile` and `fly.toml` were not executed.
- Nothing was deployed to Supabase, Vercel, or Fly. RLS SQL was not applied to a hosted Supabase project. It was reviewed and the schema it depends on is the one the tests migrate.
- SEC EDGAR was not called. Without `SEC_EDGAR_USER_AGENT` its status is `needs_credential` (covered by a unit test). Nominatim was not called; with `KOSINT_CONTACT` set its status is `active` until a request fails robots.txt or the API.
- No live xAI, OpenAI, or Anthropic call. The citation filter is covered by the fake-provider test.
- MapLibre was not screenshot-tested, and OpenStreetMap tiles were not confirmed to load.
- The phone viewport was 390×844 in Chrome, not a physical iPhone.
- The stored live investigation used Bing News only. RSS, UN News, and World Bank were requested and reported no errors, and the separate probe shows World Bank and UN News return items, but the source budget of 10 was filled by Bing before those items were kept.

## Blockers

None for local use. A hosted deploy needs the operator's Supabase database URI, JWT secret, Fly app, and Vercel project. Those secrets are not in the repo.

## Follow-up (same day)

- CI on `ffa53a6`: both `api` and `web` jobs succeeded (push and pull_request runs).
- Arabic UI: dashboard counts, statuses, agent names, collector states, and other chrome go through the i18n layer. The mobile nav is in the page flow, so the Recent list scrolls above it (measured gap about 50px at 390×844).
- API image `kin-api:phase1` (`sha256:835d3c0c6211`, about 191 MB) built from the root Dockerfile. A container on port 8010 reached `/api/health` with Postgres and pgvector 0.6.0 after `alembic upgrade head`.

## Next

1. Deploy with [DEPLOY.md](DEPLOY.md) and set `CORS_ORIGINS` to the Vercel origin.
2. Set `SEC_EDGAR_USER_AGENT` and confirm a filing search.
3. Point Nominatim at a real contact address and confirm one geocode under the 1 request/second limit.
4. Choose an IMF series that returns observations for the Gulf, or show the empty series as `failing` after a probe.
5. Put a tile provider with a usage policy you accept in front of the map.
6. Optional: set `XAI_API_KEY` and confirm a cited assessment on a fresh investigation.
