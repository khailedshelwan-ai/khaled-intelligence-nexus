-- KHALED INTELLIGENCE NEXUS phase 1 schema (PostgreSQL + pgvector).
-- Applied by the API on startup and by `alembic upgrade head`.
-- Supabase: run this file, then 002_rls.sql. The API connects as a role that bypasses RLS.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS investigations (
    id BIGSERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    query TEXT NOT NULL,
    subject_type TEXT NOT NULL DEFAULT 'topic',
    language TEXT NOT NULL DEFAULT 'en',
    status TEXT NOT NULL DEFAULT 'created',
    params TEXT NOT NULL DEFAULT '{}',
    plan TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    error TEXT
);

CREATE TABLE IF NOT EXISTS sources (
    id BIGSERIAL PRIMARY KEY,
    url TEXT,
    canonical_url TEXT,
    domain TEXT,
    publisher TEXT,
    source_type TEXT,
    reliability TEXT,
    title TEXT,
    author TEXT,
    published_at TEXT,
    retrieved_at TEXT NOT NULL,
    language TEXT,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL UNIQUE,
    origin_group TEXT,
    collector TEXT NOT NULL,
    full_text INTEGER NOT NULL DEFAULT 0,
    flags TEXT NOT NULL DEFAULT '[]',
    meta TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_sources_url ON sources (canonical_url);
CREATE INDEX IF NOT EXISTS ix_sources_origin ON sources (origin_group);
CREATE INDEX IF NOT EXISTS ix_sources_fts ON sources USING gin (
    to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(content, ''))
);

CREATE TABLE IF NOT EXISTS source_versions (
    id BIGSERIAL PRIMARY KEY,
    canonical_url TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    checked_at TEXT NOT NULL,
    http_status INTEGER,
    note TEXT
);

CREATE TABLE IF NOT EXISTS investigation_sources (
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    source_id BIGINT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    added_at TEXT NOT NULL,
    provenance TEXT NOT NULL,
    query TEXT,
    PRIMARY KEY (investigation_id, source_id)
);

CREATE TABLE IF NOT EXISTS chunks (
    id BIGSERIAL PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL,
    text TEXT NOT NULL,
    vec BYTEA NOT NULL,
    embedding vector(64)
);
CREATE INDEX IF NOT EXISTS ix_chunks_source ON chunks (source_id);
CREATE INDEX IF NOT EXISTS ix_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS entities (
    id BIGSERIAL PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    norm_key TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    country_code TEXT,
    lat DOUBLE PRECISION,
    lon DOUBLE PRECISION,
    origin TEXT NOT NULL DEFAULT 'extracted'
);

CREATE TABLE IF NOT EXISTS entity_mentions (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    entity_id BIGINT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    source_id BIGINT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    surface TEXT NOT NULL,
    sentence TEXT NOT NULL,
    method TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_mentions_inv ON entity_mentions (investigation_id, entity_id);

CREATE TABLE IF NOT EXISTS relationships (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    src_entity_id BIGINT NOT NULL REFERENCES entities(id),
    dst_entity_id BIGINT NOT NULL REFERENCES entities(id),
    rel_type TEXT NOT NULL,
    source_id BIGINT NOT NULL REFERENCES sources(id),
    excerpt TEXT NOT NULL,
    event_date TEXT,
    confidence TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    method TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_rel_inv ON relationships (investigation_id);

CREATE TABLE IF NOT EXISTS events (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    event_date TEXT,
    date_precision TEXT NOT NULL,
    event_type TEXT NOT NULL,
    description TEXT NOT NULL,
    source_id BIGINT NOT NULL REFERENCES sources(id),
    entity_ids TEXT NOT NULL DEFAULT '[]',
    also_reported_by TEXT NOT NULL DEFAULT '[]',
    cooperation_score DOUBLE PRECISION NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_events_inv ON events (investigation_id, event_date);

CREATE TABLE IF NOT EXISTS claims (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    claim_key TEXT NOT NULL,
    text TEXT NOT NULL,
    claimant TEXT,
    source_id BIGINT NOT NULL REFERENCES sources(id),
    cluster_id INTEGER,
    epistemic_label TEXT NOT NULL DEFAULT 'reported_claim',
    verification_status TEXT NOT NULL DEFAULT 'unverified',
    confidence TEXT NOT NULL DEFAULT 'low',
    evidence_quality TEXT,
    independent_sources INTEGER NOT NULL DEFAULT 1,
    outstanding_questions TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS ix_claims_inv ON claims (investigation_id);

CREATE TABLE IF NOT EXISTS claim_evidence (
    id BIGSERIAL PRIMARY KEY,
    claim_id BIGINT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    source_id BIGINT NOT NULL REFERENCES sources(id),
    stance TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    similarity DOUBLE PRECISION,
    reason TEXT,
    published_at TEXT,
    collected_at TEXT,
    provenance TEXT,
    verification_status TEXT,
    confidence TEXT
);
CREATE INDEX IF NOT EXISTS ix_claim_evidence_claim ON claim_evidence (claim_id);

CREATE TABLE IF NOT EXISTS findings (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    agent TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    epistemic_label TEXT NOT NULL,
    confidence TEXT NOT NULL DEFAULT 'low',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_findings_inv ON findings (investigation_id, kind);

CREATE TABLE IF NOT EXISTS agent_runs (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    agent TEXT NOT NULL,
    status TEXT NOT NULL,
    depends_on TEXT NOT NULL DEFAULT '[]',
    started_at TEXT,
    finished_at TEXT,
    summary TEXT,
    metrics TEXT NOT NULL DEFAULT '{}',
    evaluation TEXT NOT NULL DEFAULT '{}',
    error TEXT
);
CREATE INDEX IF NOT EXISTS ix_runs_inv ON agent_runs (investigation_id);

CREATE TABLE IF NOT EXISTS reports (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    language TEXT NOT NULL,
    created_at TEXT NOT NULL,
    qc_status TEXT NOT NULL,
    qc TEXT NOT NULL DEFAULT '{}',
    markdown_path TEXT,
    html_path TEXT,
    docx_path TEXT,
    pdf_path TEXT,
    published INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS approvals (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    action TEXT NOT NULL,
    reason TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending',
    requested_at TEXT NOT NULL,
    decided_at TEXT,
    decided_by TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id BIGSERIAL PRIMARY KEY,
    ts TEXT NOT NULL,
    actor TEXT,
    action TEXT NOT NULL,
    detail TEXT
);

CREATE TABLE IF NOT EXISTS documents (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT REFERENCES investigations(id) ON DELETE CASCADE,
    source_id BIGINT REFERENCES sources(id) ON DELETE CASCADE,
    title TEXT,
    url TEXT,
    filename TEXT,
    collector TEXT,
    mime TEXT,
    bytes INTEGER,
    collected_at TEXT NOT NULL,
    full_text INTEGER NOT NULL DEFAULT 0,
    UNIQUE (investigation_id, source_id)
);

CREATE TABLE IF NOT EXISTS hypotheses (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    finding_id BIGINT,
    code TEXT,
    statement TEXT NOT NULL,
    likelihood TEXT,
    confidence TEXT NOT NULL DEFAULT 'low',
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_hypotheses_inv ON hypotheses (investigation_id);

CREATE TABLE IF NOT EXISTS assessments (
    id BIGSERIAL PRIMARY KEY,
    investigation_id BIGINT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    finding_id BIGINT,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    epistemic_label TEXT NOT NULL,
    confidence TEXT NOT NULL DEFAULT 'low',
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_assessments_inv ON assessments (investigation_id, kind);

CREATE TABLE IF NOT EXISTS watchlists (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    query TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    created_by TEXT,
    created_at TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS alerts (
    id BIGSERIAL PRIMARY KEY,
    watchlist_id BIGINT REFERENCES watchlists(id) ON DELETE CASCADE,
    investigation_id BIGINT REFERENCES investigations(id) ON DELETE SET NULL,
    source_id BIGINT REFERENCES sources(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_alerts_watch_source ON alerts (watchlist_id, source_id);

CREATE OR REPLACE VIEW evidence AS
SELECT ce.id, ce.claim_id, ce.source_id, ce.stance, ce.excerpt, ce.similarity, ce.reason,
       ce.published_at, ce.collected_at, ce.provenance, ce.verification_status, ce.confidence,
       c.investigation_id, c.claim_key, c.text AS claim_text, c.epistemic_label,
       s.url, s.publisher, s.reliability, s.origin_group, s.title AS source_title
FROM claim_evidence ce
JOIN claims c ON c.id = ce.claim_id
JOIN sources s ON s.id = ce.source_id;

CREATE OR REPLACE VIEW audit_logs AS
SELECT id, ts, actor, action, detail FROM audit_log;

CREATE OR REPLACE FUNCTION kin_audit_immutable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_log is append-only';
END;
$$;

DROP TRIGGER IF EXISTS audit_log_no_update ON audit_log;
CREATE TRIGGER audit_log_no_update
BEFORE UPDATE OR DELETE ON audit_log
FOR EACH ROW EXECUTE FUNCTION kin_audit_immutable();
