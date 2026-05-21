# Phase 1 — Schema Migration

**Routing:** `drafting` tag → llama-3.3-70b (spec) | `code_writing` → qwen/qwen2.5-coder-32b-instruct (implementation)
**Effort:** Low — spec is fully locked, DDL only, no design decisions
**Output:** `migrations/001_ground_ai.sql`

---

## Objective

Additive-only migration. No destructive changes to existing AiBriefing tables.
Run once against `aibriefing.db` to add source tier columns and new topic tables.

---

## Pre-migration: existing schema check

Before running, verify these tables exist in `aibriefing.db`:
- `items(id, source_name, title, url, content, published_at, ...)`
- Check if `sources` table exists: `SELECT name FROM sqlite_master WHERE type='table' AND name='sources';`

---

## Migration file: `migrations/001_ground_ai.sql`

```sql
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
    independence_signals TEXT,          -- JSON: {ownership, conflicts[], sponsorships[]}
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sources_name ON sources(name);
CREATE INDEX IF NOT EXISTS idx_sources_tier ON sources(tier);

-- Backfill sources from distinct items.source_name values
INSERT OR IGNORE INTO sources (name)
SELECT DISTINCT source_name FROM items WHERE source_name IS NOT NULL;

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
    item_id INTEGER NOT NULL REFERENCES items(id),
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
    item_id INTEGER NOT NULL REFERENCES items(id),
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
```

---

## Application script: `migrations/apply_migration.py`

```python
#!/usr/bin/env python3
"""Apply migration 001_ground_ai.sql to aibriefing.db."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "aibriefing.db"
SQL_PATH = Path(__file__).parent / "001_ground_ai.sql"


def already_applied(conn: sqlite3.Connection, version: str) -> bool:
    try:
        row = conn.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?", (version,)
        ).fetchone()
        return row is not None
    except sqlite3.OperationalError:
        return False


def apply():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"DB not found: {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    if already_applied(conn, "001_ground_ai"):
        print("Migration 001_ground_ai already applied. Skipping.")
        conn.close()
        return

    sql = SQL_PATH.read_text(encoding="utf-8")
    conn.executescript(sql)
    conn.commit()
    conn.close()
    print("Migration 001_ground_ai applied successfully.")


if __name__ == "__main__":
    apply()
```

---

## Verification queries

Run after migration to confirm:

```sql
-- Confirm all tables exist
SELECT name FROM sqlite_master WHERE type='table'
  AND name IN ('sources','topics','topic_items','predictions','schema_migrations');
-- Expected: 5 rows

-- Confirm sources backfill
SELECT COUNT(*) FROM sources;
-- Expected: > 0 (one row per distinct source_name in items)

-- Confirm migration version recorded
SELECT * FROM schema_migrations;
-- Expected: ('001_ground_ai', <timestamp>)
```

---

## Notes

- `items.source_name` is a free-text field in the existing schema — the backfill INSERT creates a row per distinct value with no tier/rating data yet. Phase 2 populates those fields by matching `sources.name` to entries in `source_ratings.json`.
- No column renames or type changes to existing tables. Safe for existing AiBriefing queries.
- Foreign key: `topic_items.item_id` → `items.id`. SQLite FK enforcement is opt-in; the migration enables it with `PRAGMA foreign_keys = ON`, but note the pragma is per-connection — the application layer must also set it.
- `predictions.made_at` uses item's `published_at` in practice, not insert time. The application layer sets this explicitly when inserting.
