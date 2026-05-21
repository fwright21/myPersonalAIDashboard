-- Ground AI: Phase 7 claim and evidence intelligence.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS topic_claims (
    id INTEGER PRIMARY KEY,
    topic_id INTEGER NOT NULL REFERENCES topics(id),
    claim_text TEXT NOT NULL,
    claim_type TEXT NOT NULL
        CHECK (claim_type IN (
            'capability','quality','benchmark','timeline',
            'adoption','economic','labor','safety','other'
        )),
    object_name TEXT,
    actor TEXT,
    status TEXT NOT NULL DEFAULT 'unknown'
        CHECK (status IN (
            'supported','promising','early','overhyped',
            'contradicted','mixed','unknown'
        )),
    confidence REAL NOT NULL DEFAULT 0.0,
    evidence_level TEXT NOT NULL DEFAULT 'none'
        CHECK (evidence_level IN ('none','weak','moderate','strong')),
    verdict_summary TEXT,
    missing_coverage_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(topic_id)
);

CREATE INDEX IF NOT EXISTS idx_topic_claims_topic ON topic_claims(topic_id);
CREATE INDEX IF NOT EXISTS idx_topic_claims_status ON topic_claims(status);
CREATE INDEX IF NOT EXISTS idx_topic_claims_claim_type ON topic_claims(claim_type);

ALTER TABLE topic_items ADD COLUMN item_role TEXT;
ALTER TABLE topic_items ADD COLUMN stance TEXT;
ALTER TABLE topic_items ADD COLUMN evidence_strength TEXT;
ALTER TABLE topic_items ADD COLUMN source_class TEXT;
ALTER TABLE topic_items ADD COLUMN claim_relevance REAL DEFAULT 0.0;

CREATE INDEX IF NOT EXISTS idx_topic_items_role ON topic_items(item_role);
CREATE INDEX IF NOT EXISTS idx_topic_items_stance ON topic_items(stance);

INSERT OR IGNORE INTO schema_migrations (version) VALUES ('003_claim_evidence');

