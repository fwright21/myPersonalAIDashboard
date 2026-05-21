# Phase 6 — Unified Coverage Items

**Routing:** `schema_design` + `data_pipeline` tag -> claude-sonnet-4-6 Medium
**Effort:** Medium — fixes the current product/data mismatch
**Output:** `coverage_items` layer, source normalization, backfill from `raw_sources` + `prediction_sources`, topic detection reads from full briefing corpus

---

## Objective

Ground AI currently clusters only `prediction_sources`, which means most AiBriefing coverage is invisible to topics. The live DB already has far more signal in `raw_sources` than in `prediction_sources`.

This phase creates a normalized coverage layer so every ingested item can participate in Ground AI:

- HN stories
- Reddit posts
- YouTube videos
- blogs/RSS
- arXiv papers
- prediction/newsletter sources
- later: saved Telegram posts, GitHub issues, job-market/labor sources

The product shift is:

> Do not cluster a tiny prediction feed. Cluster the full coverage corpus around concrete AI claims/events.

---

## Product Principle

Ground News is not useful because it has articles. It is useful because it groups many articles around the same story and shows coverage differences.

For Ground AI, the unit flowing through the system must be a **coverage item**:

```text
one item from one source, saying something about an AI claim/event
```

Examples:

- OpenAI blog post announcing a feature
- arXiv paper claiming a benchmark result
- HN thread discussing whether the feature works
- Reddit post reporting practitioner failures
- YouTube creator amplifying the feature
- policy/safety source analyzing risk

---

## New Data Model

### `coverage_items`

Additive migration: `migrations/002_coverage_items.sql`.

```sql
CREATE TABLE IF NOT EXISTS coverage_items (
    id INTEGER PRIMARY KEY,
    origin_table TEXT NOT NULL,              -- raw_sources|prediction_sources|saved_posts|manual
    origin_id INTEGER NOT NULL,
    source_key TEXT NOT NULL,                -- normalized key, e.g. hacker_news, reddit_localllama
    source_type TEXT,                        -- hn|reddit|youtube|blog|arxiv|newsletter|journalism|vendor|benchmark
    title TEXT NOT NULL,
    summary TEXT,
    url TEXT,
    published_at TIMESTAMP,
    ingested_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    score REAL,                              -- HN points, Reddit score, stars, views, etc. when available
    raw_metadata TEXT,                       -- JSON payload for source-specific fields
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','duplicate','ignored')),
    UNIQUE(origin_table, origin_id)
);

CREATE INDEX IF NOT EXISTS idx_coverage_items_source_key ON coverage_items(source_key);
CREATE INDEX IF NOT EXISTS idx_coverage_items_source_type ON coverage_items(source_type);
CREATE INDEX IF NOT EXISTS idx_coverage_items_published_at ON coverage_items(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_coverage_items_hash ON coverage_items(content_hash);
```

### `source_aliases`

Source ratings are only useful if item sources resolve to real source keys. `raw_sources.source_type = reddit` is too broad.

```sql
CREATE TABLE IF NOT EXISTS source_aliases (
    id INTEGER PRIMARY KEY,
    alias TEXT UNIQUE NOT NULL,              -- raw observed label/domain/subreddit/channel
    source_key TEXT NOT NULL,                -- key in source_ratings.json
    confidence REAL NOT NULL DEFAULT 1.0,
    for_human_review INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_source_aliases_source_key ON source_aliases(source_key);
```

### `topic_items` Compatibility

Existing `topic_items.item_id` currently points to `prediction_sources.id`. Do not destroy it in-place.

Add a new nullable column:

```sql
ALTER TABLE topic_items ADD COLUMN coverage_item_id INTEGER REFERENCES coverage_items(id);
CREATE INDEX IF NOT EXISTS idx_topic_items_coverage_item ON topic_items(coverage_item_id);
```

During migration:

- existing topic items keep `item_id`
- new topic items set `coverage_item_id`
- web queries prefer `coverage_item_id`, fall back to `prediction_sources`

Longer term, `item_id` can be deprecated.

---

## Source Normalization

Implement `ground_ai/sources.py`.

```python
def normalize_source(raw_item: dict) -> dict:
    """
    Return:
    {
      "source_key": "reddit_localllama",
      "source_type": "reddit",
      "confidence": 0.91,
      "for_human_review": false,
      "display_hint": "r/LocalLLaMA"
    }
    """
```

Rules:

| Input | Normalized |
|---|---|
| `prediction_sources.source_name = latent_space` | `latent_space` |
| `prediction_sources.source_name = state_of_ai` | `state_of_ai` |
| `raw_sources.source_type = hn` | `hacker_news` |
| Reddit URL contains `/r/LocalLLaMA/` | `reddit_localllama` |
| Reddit URL contains `/r/MachineLearning/` | `reddit_machinelearning` |
| Reddit URL contains `/r/singularity/` | `reddit_singularity` |
| YouTube URL/channel known | specific channel key if known, else `youtube_ai_creators` |
| arXiv URL | `arxiv_cs_ai` |
| Hugging Face blog URL | `huggingface_blog` |
| OpenAI blog URL | `openai_blog` |
| Anthropic URL | `anthropic_blog` |
| unknown blog domain | `blog_unknown_<domain_hash>`, flagged for review |

Unknown sources must not silently become Tier 6. They should be visible as **unrated** until reviewed.

---

## Backfill Algorithm

Implement `ground_ai/coverage.py`.

```python
def backfill_coverage_items(days: int | None = None) -> dict:
    """
    Backfill coverage_items from raw_sources and prediction_sources.
    Idempotent: safe to rerun.
    Returns counts by origin/source_type.
    """
```

Steps:

1. Read `prediction_sources`.
2. Read `raw_sources`.
3. Normalize source.
4. Compute `content_hash = sha256(normalized_title + canonical_url)`.
5. Insert `coverage_items`.
6. Mark exact duplicate hashes as `duplicate` if they point to the same URL/title.
7. Upsert aliases into `source_aliases`.

For `raw_sources`, use:

- `created_at` as `ingested_at`
- `date` as fallback `published_at`
- `score` as source engagement signal
- title/url only; summary may be null

For `prediction_sources`, use:

- `summary` if available
- `published_date` as `published_at`
- `fetched_at` as `ingested_at`

---

## Topic Detection Changes

Update `ground_ai/topics.py`:

### Before

```sql
FROM prediction_sources ps
WHERE ps.fetched_at >= ?
```

### After

```sql
FROM coverage_items ci
WHERE ci.ingested_at >= ?
  AND ci.status = 'active'
  AND ci.id NOT IN (
      SELECT coverage_item_id FROM topic_items
      WHERE coverage_item_id IS NOT NULL
  )
```

Topic detection should read:

```python
{
  "id": coverage_item_id,
  "source_key": "...",
  "source_type": "...",
  "title": "...",
  "summary": "...",
  "url": "...",
  "published_at": "..."
}
```

Chroma IDs must change from `ps_{id}` to `ci_{id}` for new records.

---

## Web Query Changes

Update `ground_ai_web/queries.py`:

- prefer `coverage_items`
- fall back to `prediction_sources` only for old rows
- use `source_key` for ratings
- show unrated source class separately rather than hiding it

Topic pages should display source labels from source ratings where available:

```python
display_name = rating["display_name"] if rating else coverage_item["source_key"]
```

---

## Guardrails

- Do not call out individual people by default.
- If an item source is a person-owned channel/account, classify the source class, not the person.
- UI copy should say "Social/creator coverage is high", not "Person X is hyping this".
- Unknown source ratings must be flagged for human review, not treated as trustworthy.
- For topics with fewer than 3 distinct source keys, label all scores as "insufficient coverage".

---

## Integration Points

`briefing.py` post-ingestion order:

```python
from ground_ai.coverage import backfill_coverage_items
from ground_ai.topics import detect_topics_from_recent_items
from ground_ai.aggregator import refresh_aggregations

backfill_coverage_items(days=14)
detect_topics_from_recent_items(days=7)
refresh_aggregations(updated_only=True)
```

---

## Definition of Done

- [ ] `coverage_items` table exists and is populated from `raw_sources` + `prediction_sources`
- [ ] Backfill is idempotent
- [ ] At least 90% of recent `raw_sources` rows become active `coverage_items`
- [ ] Topic detection reads from `coverage_items`
- [ ] Web topic pages show HN/Reddit/blog/arXiv/YouTube coverage when relevant
- [ ] Existing `prediction_sources` topics still render via fallback
- [ ] Unknown sources are visible as unrated/for-review
- [ ] No topic with fewer than 3 distinct source keys presents a confident hype-gap judgment

