-- 001: core schema for KHALED STRATEGIC OSINT
CREATE TABLE IF NOT EXISTS investigations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    query TEXT NOT NULL,
    subject_type TEXT NOT NULL DEFAULT 'topic',
    language TEXT NOT NULL DEFAULT 'en',
    status TEXT NOT NULL DEFAULT 'created',  -- created|awaiting_approval|running|completed|needs_review|failed
    params TEXT NOT NULL DEFAULT '{}',
    plan TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    error TEXT
);

-- Sources are global (shared knowledge base); investigations link to them.
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT,
    canonical_url TEXT,
    domain TEXT,
    publisher TEXT,
    source_type TEXT,              -- news|official|wire|think_tank|reference|user_file|unknown ...
    reliability TEXT,              -- Admiralty source grade A-F
    title TEXT,
    author TEXT,
    published_at TEXT,             -- as stated by the source (ISO-8601, UTC) or NULL if unknown
    retrieved_at TEXT NOT NULL,    -- when THIS system fetched it (UTC)
    language TEXT,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL UNIQUE,
    origin_group TEXT,             -- independence grouping key (wire/syndication/near-dup)
    collector TEXT NOT NULL,       -- which collector produced it
    full_text INTEGER NOT NULL DEFAULT 0, -- 1 if article body fetched, 0 if only feed snippet
    flags TEXT NOT NULL DEFAULT '[]', -- e.g. ["possible_prompt_injection"]
    meta TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_sources_url ON sources(canonical_url);

CREATE TABLE IF NOT EXISTS source_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_url TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    checked_at TEXT NOT NULL,
    http_status INTEGER,
    note TEXT
);

CREATE TABLE IF NOT EXISTS investigation_sources (
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    added_at TEXT NOT NULL,
    provenance TEXT NOT NULL,      -- retrieved (new this run) | knowledge_base (historical record reused)
    query TEXT,
    PRIMARY KEY (investigation_id, source_id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS sources_fts USING fts5(
    title, content, content='sources', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS sources_ai AFTER INSERT ON sources BEGIN
  INSERT INTO sources_fts(rowid, title, content) VALUES (new.id, new.title, new.content);
END;
CREATE TRIGGER IF NOT EXISTS sources_ad AFTER DELETE ON sources BEGIN
  INSERT INTO sources_fts(sources_fts, rowid, title, content) VALUES('delete', old.id, old.title, old.content);
END;

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL,
    text TEXT NOT NULL,
    vec BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_chunks_source ON chunks(source_id);

CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_name TEXT NOT NULL,
    norm_key TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL,            -- person|country|organization|government_body|company|media|think_tank|location|group|unknown
    aliases TEXT NOT NULL DEFAULT '[]',
    country_code TEXT,
    lat REAL, lon REAL,
    origin TEXT NOT NULL DEFAULT 'extracted' -- gazetteer|extracted|llm
);

CREATE TABLE IF NOT EXISTS entity_mentions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    entity_id INTEGER NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    surface TEXT NOT NULL,
    sentence TEXT NOT NULL,
    method TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_mentions_inv ON entity_mentions(investigation_id, entity_id);

CREATE TABLE IF NOT EXISTS relationships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    src_entity_id INTEGER NOT NULL REFERENCES entities(id),
    dst_entity_id INTEGER NOT NULL REFERENCES entities(id),
    rel_type TEXT NOT NULL,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    excerpt TEXT NOT NULL,
    event_date TEXT,
    confidence TEXT NOT NULL,       -- low|moderate|high
    verification_status TEXT NOT NULL, -- single_source|corroborated|co_occurrence_only
    method TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_rel_inv ON relationships(investigation_id);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    event_date TEXT,
    date_precision TEXT NOT NULL,   -- day|month|year|publication_proxy|unknown
    event_type TEXT NOT NULL,
    description TEXT NOT NULL,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    entity_ids TEXT NOT NULL DEFAULT '[]',
    also_reported_by TEXT NOT NULL DEFAULT '[]', -- other source ids describing the same event
    cooperation_score REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_events_inv ON events(investigation_id, event_date);

CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    claim_key TEXT NOT NULL,        -- human-readable id e.g. C-0007
    text TEXT NOT NULL,
    claimant TEXT,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    cluster_id INTEGER,
    epistemic_label TEXT NOT NULL DEFAULT 'reported_claim', -- verified_fact|reported_claim|contested|unknown
    verification_status TEXT NOT NULL DEFAULT 'unverified', -- corroborated|single_source|contested|unverified
    confidence TEXT NOT NULL DEFAULT 'low',
    evidence_quality TEXT,
    independent_sources INTEGER NOT NULL DEFAULT 1,
    outstanding_questions TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS ix_claims_inv ON claims(investigation_id);

CREATE TABLE IF NOT EXISTS claim_evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    stance TEXT NOT NULL,           -- supports|contradicts
    excerpt TEXT NOT NULL,
    similarity REAL,
    reason TEXT
);

CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    agent TEXT NOT NULL,
    kind TEXT NOT NULL,             -- hypothesis|scenario|indicator|risk|gap|narrative|actor|dyad|redteam|assessment|qc
    title TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    epistemic_label TEXT NOT NULL,  -- assessment|hypothesis|unknown|reported_claim|verified_fact
    confidence TEXT NOT NULL DEFAULT 'low',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_findings_inv ON findings(investigation_id, kind);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    agent TEXT NOT NULL,
    status TEXT NOT NULL,           -- pending|running|succeeded|failed|skipped|blocked
    depends_on TEXT NOT NULL DEFAULT '[]',
    started_at TEXT, finished_at TEXT,
    summary TEXT, metrics TEXT NOT NULL DEFAULT '{}',
    evaluation TEXT NOT NULL DEFAULT '{}',
    error TEXT
);
CREATE INDEX IF NOT EXISTS ix_runs_inv ON agent_runs(investigation_id);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    language TEXT NOT NULL,
    created_at TEXT NOT NULL,
    qc_status TEXT NOT NULL,        -- passed|failed|overridden
    qc TEXT NOT NULL DEFAULT '{}',
    markdown_path TEXT, html_path TEXT, docx_path TEXT, pdf_path TEXT
);

CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    action TEXT NOT NULL,
    reason TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending', -- pending|approved|rejected
    requested_at TEXT NOT NULL,
    decided_at TEXT, decided_by TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL, actor TEXT, action TEXT NOT NULL, detail TEXT
);
