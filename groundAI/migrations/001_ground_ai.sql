-- Ground AI: Phase 1 schema migration
-- Additive only. Safe to re-run (uses IF NOT EXISTS / checks before ALTER).
-- Run: sqlite3 aibriefing.db < migrations/001_ground_ai.sql

PRAGMA foreign_keys = ON;

-- ─────────────────────────────────────────────
-- 1. SOURCES TABLE
-- Create normalised sources table if it doesn't exist.
-- Backfill from items.source_name after creation.
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,          -- matches items.source_name
    display_name TEXT,
    url TEXT,
    tier INTEGER,                       -- 1–8 per Ground AI tier system
    factuality_rating TEXT,             -- high|medium|low|mixed
    hype_tendency TEXT,                 -- low|medium|high
    independence_signals TEXT,           -- JSON: {ownership, conflicts[], sponsorships[]}
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sources_name ON sources(name);
CREATE INDEX IF NOT EXISTS idx_sources_tier ON sources(tier);

-- Backfill sources from distinct source_name values in prediction_sources (existing items table)
INSERT OR IGNORE INTO sources (name)
SELECT DISTINCT source_name FROM prediction_sources WHERE source_name IS NOT NULL;

-- ─────────────────────────────────────────────
-- 2. TOPICS TABLE
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS topics (
    id INTEGER PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL
        CHECK (category IN ('model_release','tool','paper','claim','announcement','benchmark','other')),
    entity TEXT,
    description TEXT,
    first_detected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    item_count INTEGER DEFAULT 0,
    hype_score REAL,
    practitioner_score REAL,
    benchmark_score REAL,
    hype_gap REAL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','archived','merged')),
    merged_into_topic_id INTEGER REFERENCES topics(id)
);

CREATE INDEX IF NOT EXISTS idx_topics_slug ON topics(slug);
CREATE INDEX IF NOT EXISTS idx_topics_last_updated ON topics(last_updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_topics_category ON topics(category);
CREATE INDEX IF NOT EXISTS idx_topics_hype_gap ON topics(hype_gap DESC);
CREATE INDEX IF NOT EXISTS idx_topics_status ON topics(status);

-- ─────────────────────────────────────────────
-- 3. TOPIC_ITEMS TABLE
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS topic_items (
    topic_id INTEGER NOT NULL REFERENCES topics(id),
    item_id INTEGER NOT NULL REFERENCES prediction_sources(id),
    relevance_score REAL NOT NULL DEFAULT 0.0,
    classification TEXT
        CHECK (classification IN (
            'claim','review','benchmark','discussion',
            'hype','skeptical','neutral','announcement',NULL
        )),
    sentiment TEXT
        CHECK (sentiment IN ('positive','negative','mixed','neutral',NULL)),
    excerpt TEXT,
    classified_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (topic_id, item_id)
);

CREATE INDEX IF NOT EXISTS idx_topic_items_topic ON topic_items(topic_id);
CREATE INDEX IF NOT EXISTS idx_topic_items_item ON topic_items(item_id);
CREATE INDEX IF NOT EXISTS idx_topic_items_classification ON topic_items(classification);

-- ─────────────────────────────────────────────
-- 4. PREDICTIONS TABLE
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY,
    topic_id INTEGER NOT NULL REFERENCES topics(id),
    item_id INTEGER NOT NULL REFERENCES prediction_sources(id),
    text TEXT NOT NULL,
    claim_type TEXT
        CHECK (claim_type IN ('capability','timeline','impact','displacement',NULL)),
    verifiability TEXT
        CHECK (verifiability IN ('verifiable','partially','unverifiable',NULL)),
    made_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    outcome TEXT NOT NULL DEFAULT 'pending'
        CHECK (outcome IN ('pending','borne_out','contradicted','unclear')),
    verified_at TIMESTAMP,
    verification_notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_predictions_topic ON predictions(topic_id);
CREATE INDEX IF NOT EXISTS idx_predictions_outcome ON predictions(outcome);
CREATE INDEX IF NOT EXISTS idx_predictions_item ON predictions(item_id);

-- ─────────────────────────────────────────────
-- 5. SCHEMA VERSION TRACKING
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT OR IGNORE INTO schema_migrations (version) VALUES ('001_ground_ai');