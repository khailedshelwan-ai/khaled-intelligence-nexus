-- Phase 1 additions for the SQLite fallback (tests / offline). No pgvector type.
ALTER TABLE reports ADD COLUMN published INTEGER NOT NULL DEFAULT 0;
ALTER TABLE claim_evidence ADD COLUMN published_at TEXT;
ALTER TABLE claim_evidence ADD COLUMN collected_at TEXT;
ALTER TABLE claim_evidence ADD COLUMN provenance TEXT;
ALTER TABLE claim_evidence ADD COLUMN verification_status TEXT;
ALTER TABLE claim_evidence ADD COLUMN confidence TEXT;

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER REFERENCES investigations(id) ON DELETE CASCADE,
    source_id INTEGER REFERENCES sources(id) ON DELETE CASCADE,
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
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    finding_id INTEGER,
    code TEXT,
    statement TEXT NOT NULL,
    likelihood TEXT,
    confidence TEXT NOT NULL DEFAULT 'low',
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    finding_id INTEGER,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    epistemic_label TEXT NOT NULL,
    confidence TEXT NOT NULL DEFAULT 'low',
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS watchlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    query TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    created_by TEXT,
    created_at TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    watchlist_id INTEGER REFERENCES watchlists(id) ON DELETE CASCADE,
    investigation_id INTEGER REFERENCES investigations(id) ON DELETE SET NULL,
    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
  SELECT RAISE(ABORT, 'audit_log is append-only');
END;
CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
  SELECT RAISE(ABORT, 'audit_log is append-only');
END;
