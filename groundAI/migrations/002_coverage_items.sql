-- Ground AI: Phase 6 unified coverage items.
-- Additive except for a compatibility rebuild of topic_items so new rows can
-- reference coverage_items instead of prediction_sources.

PRAGMA foreign_keys = OFF;

CREATE TABLE IF NOT EXISTS coverage_items (
    id INTEGER PRIMARY KEY,
    origin_table TEXT NOT NULL,
    origin_id INTEGER NOT NULL,
    source_key TEXT NOT NULL,
    source_type TEXT,
    title TEXT NOT NULL,
    summary TEXT,
    url TEXT,
    published_at TIMESTAMP,
    ingested_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    score REAL,
    raw_metadata TEXT,
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','duplicate','ignored')),
    UNIQUE(origin_table, origin_id)
);

CREATE INDEX IF NOT EXISTS idx_coverage_items_source_key ON coverage_items(source_key);
CREATE INDEX IF NOT EXISTS idx_coverage_items_source_type ON coverage_items(source_type);
CREATE INDEX IF NOT EXISTS idx_coverage_items_published_at ON coverage_items(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_coverage_items_ingested_at ON coverage_items(ingested_at DESC);
CREATE INDEX IF NOT EXISTS idx_coverage_items_hash ON coverage_items(content_hash);
CREATE INDEX IF NOT EXISTS idx_coverage_items_status ON coverage_items(status);

CREATE TABLE IF NOT EXISTS source_aliases (
    id INTEGER PRIMARY KEY,
    alias TEXT UNIQUE NOT NULL,
    source_key TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 1.0,
    for_human_review INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_source_aliases_source_key ON source_aliases(source_key);

CREATE TABLE IF NOT EXISTS topic_items_v2 (
    id INTEGER PRIMARY KEY,
    topic_id INTEGER NOT NULL REFERENCES topics(id),
    item_id INTEGER REFERENCES prediction_sources(id),
    coverage_item_id INTEGER REFERENCES coverage_items(id),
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
    CHECK (item_id IS NOT NULL OR coverage_item_id IS NOT NULL)
);

INSERT OR IGNORE INTO topic_items_v2
    (topic_id, item_id, coverage_item_id, relevance_score, classification,
     sentiment, excerpt, classified_at)
SELECT topic_id, item_id, NULL, relevance_score, classification,
       sentiment, excerpt, classified_at
FROM topic_items;

DROP TABLE topic_items;
ALTER TABLE topic_items_v2 RENAME TO topic_items;

CREATE INDEX IF NOT EXISTS idx_topic_items_topic ON topic_items(topic_id);
CREATE INDEX IF NOT EXISTS idx_topic_items_item ON topic_items(item_id);
CREATE INDEX IF NOT EXISTS idx_topic_items_coverage_item ON topic_items(coverage_item_id);
CREATE INDEX IF NOT EXISTS idx_topic_items_classification ON topic_items(classification);
CREATE UNIQUE INDEX IF NOT EXISTS idx_topic_items_unique_legacy
    ON topic_items(topic_id, item_id)
    WHERE item_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_topic_items_unique_coverage
    ON topic_items(topic_id, coverage_item_id)
    WHERE coverage_item_id IS NOT NULL;

INSERT OR IGNORE INTO schema_migrations (version) VALUES ('002_coverage_items');

PRAGMA foreign_keys = ON;

