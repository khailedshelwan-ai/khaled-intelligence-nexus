# KHALED INTELLIGENCE NEXUS

Multi-agent OSINT and strategic intelligence platform. Phase 1 keeps the verified v0.1 analysis core (Admiralty source grades, origin clustering, claim labels, contradiction checks, ACH hypotheses, bilingual reports) and runs it on PostgreSQL + pgvector, with a Supabase-compatible auth boundary and an Arabic-first web app.

The v0.1 sources are in [`legacy/mvp`](legacy/mvp) unchanged, so the original behaviour can be compared. The running system is `apps/api` and `apps/web`.

## Architecture

```mermaid
flowchart TB
  subgraph web [apps/web]
    UI["Next.js Arabic-first UI<br/>RTL, mobile, MapLibre, React Flow"]
  end
  subgraph api [apps/api]
    API["FastAPI"]
    ORCH["Chief orchestrator<br/>DAG, parallel waves, approval gates"]
    AGENTS["Research, evidence, entity, verification,<br/>network, timeline, narrative, geopolitical,<br/>geoeconomic, strategic, red team, reporting, QC"]
    COL["Public collectors<br/>RSS, GDELT, Bing News, ddgs, files,<br/>World Bank, IMF, SEC EDGAR, UN News, Nominatim"]
    LLM["LLM adapter<br/>xAI, OpenAI-compatible, Anthropic<br/>rule-based fallback, citation check"]
  end
  subgraph data [PostgreSQL + pgvector]
    DB[("investigations, sources, documents,<br/>claims, evidence, entities, relationships,<br/>events, hypotheses, assessments,<br/>approvals, alerts, watchlists, audit_log")]
  end
  UI -->|Bearer JWT or dev token| API
  API --> ORCH
  ORCH --> AGENTS
  AGENTS --> COL
  AGENTS --> LLM
  AGENTS --> DB
  API --> DB
```

Collected text is untrusted data. An LLM, when a key is configured, may only write assessments that cite stored source ids. Sentences that cite an id the investigation does not hold are dropped. With no key, the rule-based agents still produce the ledger, the graph, and the reports.

Co-mention and correlation are stored as such. They are not treated as evidence of coordination, attribution, or intent.

## Layout

| Path | Role |
|---|---|
| `apps/api` | FastAPI service, agents, collectors, Alembic |
| `apps/web` | Next.js App Router UI |
| `supabase/migrations` | Schema + pgvector, then RLS policies |
| `legacy/mvp` | Verified v0.1 SQLite MVP, kept as plain files |
| `DEPLOY.md` | Deploy from an iPhone browser |
| `STATUS.md` | What was verified in this phase |

## Local setup

Requirements: Python 3.12, Node 22, PostgreSQL 16 with the `vector` extension.

```bash
sudo -u postgres psql -c "CREATE USER kin WITH PASSWORD 'kin' SUPERUSER;"
sudo -u postgres psql -c "CREATE DATABASE kin OWNER kin;"
sudo -u postgres psql -d kin -c "CREATE EXTENSION vector;"

python3 -m venv .venv
.venv/bin/pip install -r apps/api/requirements.txt
cp apps/api/.env.example apps/api/.env
# set DATABASE_URL and KOSINT_API_KEYS in apps/api/.env

cd apps/api
DATABASE_URL=postgresql://kin:kin@127.0.0.1:5432/kin \
  KOSINT_API_KEYS='replace-with-a-long-local-token:admin' \
  ../.venv/bin/alembic upgrade head
DATABASE_URL=postgresql://kin:kin@127.0.0.1:5432/kin \
  KOSINT_API_KEYS='replace-with-a-long-local-token:admin' \
  ../.venv/bin/uvicorn app.main:app --port 8000
```

In another shell:

```bash
cd apps/web
cp .env.example .env.local
npm ci
npm run dev
```

Open the site, paste the local token, and create an investigation. The dev server proxies `/backend` to `KIN_API_ORIGIN` (default `http://127.0.0.1:8000`).

Tests, against a real Postgres + pgvector database:

```bash
cd apps/api
TEST_DATABASE_URL=postgresql://kin:kin@127.0.0.1:5432/kin_test \
  ../.venv/bin/pytest -q
```

SQLite remains available when `DATABASE_URL` is empty. Production and CI use Postgres.

## Epistemic labels

Inherited from the MVP and covered by the same tests:

- **verified_fact** needs at least two independent origin groups, including an Admiralty A or B source, or at least three groups, inside a two-day window, with no contradiction. Syndicated copies share one origin group and do not count twice.
- **contested** is a denial or a numeric conflict.
- **reported_claim** is everything else that was written in a source.
- Hypotheses and assessments are labelled as analysis. Heuristic confidence stays low.

## Deployment

Follow [DEPLOY.md](DEPLOY.md) entirely in a phone browser: Supabase, Vercel for the web app, Fly.io for the API. Every environment variable is listed there.
