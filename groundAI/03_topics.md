# Phase 3 — Topic Detection Pipeline

**Routing:** `planning` tag → claude-sonnet-4-6 Medium (paid-first — novel algorithm design)
**Effort:** Medium — novel pipeline with failure modes to reason about; 5–7 days implementation
**Output:** `ground_ai/topics.py`, `ground_ai/prompts.py`, `ground_ai/tiers.py`

---

## Objective

After every AiBriefing ingestion cycle, scan unassigned items, cluster by topic, name them with an LLM, and associate each item with a topic + classification. This is the core intelligence layer.

---

## Module structure

```
AiBriefing/
└── ground_ai/
    ├── __init__.py
    ├── topics.py         ← this phase
    ├── tiers.py          ← this phase
    ├── prompts.py        ← this phase
    ├── aggregator.py     ← Phase 4
    ├── predictions.py    ← Phase 4
    └── data/
        └── source_ratings.json   ← Phase 2
```

---

## `ground_ai/topics.py`

### 1. Entry point

```python
def detect_topics_from_recent_items(days: int = 7) -> dict:
    """
    Main entry point called from briefing.py after ingestion.
    Returns: {topics_created: int, topics_updated: int, items_classified: int}
    """
```

### 2. Full algorithm

```
Step 1: Fetch unassigned items
    SELECT items not in topic_items (or classified > 7 days ago)
    from last `days` days, minimum 10 items required to run

Step 2: Load embeddings from Chroma
    Use existing AiBriefing embeddings collection
    For any item without an embedding, generate one (text-embedding-ada-002 or Groq)

Step 3: HDBSCAN clustering
    params:
      min_cluster_size = 3
      min_samples = 2
      metric = 'cosine'
      cluster_selection_method = 'eom'
    Noise label (-1) items → pool for fuzzy assignment after main clusters done

Step 4: For each cluster (sorted by size, largest first)
    a. Sample up to 5 representative items (highest intra-cluster similarity)
    b. LLM call: TOPIC_NAMING_PROMPT → returns {title, slug, category, entity, description} or null
    c. If null → discard cluster (too noisy or multi-topic)
    d. Embedding similarity check against existing topics (threshold 0.85):
       - Match found → update existing topic (increment item_count, refresh last_updated_at)
       - No match → create new topic row

Step 5: Classify each item in accepted clusters
    For each (item, topic) pair:
      - LLM call: ITEM_CLASSIFICATION_PROMPT → {classification, sentiment, excerpt}
      - INSERT INTO topic_items

Step 6: Fuzzy assignment for noise items
    For each noise item:
      - Embedding similarity vs all active topics (last 30 days)
      - If similarity > 0.75 → assign to closest topic (relevance_score = similarity)
      - Below threshold → leave unassigned (will be picked up in future cycle)

Step 7: Update topic stats
    For each modified topic:
      UPDATE topics SET item_count = ..., last_updated_at = NOW()
```

### 3. Slug generation

```python
def generate_slug(title: str, entity: str | None) -> str:
    """
    e.g. title="Gemma 4B Release", entity="Google DeepMind" → "gemma-4b-release"
    Lowercase, hyphenate, strip non-alphanum, max 60 chars.
    If slug collides with existing topic, append -2, -3, etc.
    """
```

### 4. Topic deduplication

```python
def find_existing_topic(
    topic_meta: dict,
    embedding: list[float],
    threshold: float = 0.85
) -> Topic | None:
    """
    1. Exact slug match → return immediately.
    2. Embedding similarity vs topics from last 30 days.
    3. If similarity > threshold → return closest match.
    4. Else None.
    """
```

Edge cases:
- Same topic, different slug (e.g. "Gemma 4b" vs "Gemma 4B Release") → similarity check catches this
- Merged topics: if `status = 'merged'`, follow `merged_into_topic_id` chain before assigning items

---

## `ground_ai/prompts.py`

### TOPIC_NAMING_PROMPT

```python
TOPIC_NAMING_PROMPT = """You are classifying AI news items to decide if they share a single discrete topic.

Items:
{item_excerpts}

Rules:
1. A discrete topic = a specific model release, tool launch, paper, policy event, or concrete claim.
2. Broad categories ("AI in healthcare") are NOT topics. Specific events ("GPT-5 released") ARE.
3. If these items do not share a single discrete topic, return null.

If they share a topic, return JSON only (no markdown):
{{
  "title": "Short descriptive title (max 60 chars)",
  "slug": "lowercase-hyphenated-slug",
  "category": "model_release|tool|paper|claim|announcement|benchmark|other",
  "entity": "Company or lab name, or null",
  "description": "One sentence summary (max 120 chars)"
}}

Return null if not a discrete topic."""
```

### ITEM_CLASSIFICATION_PROMPT

```python
ITEM_CLASSIFICATION_PROMPT = """Classify this AI news item in the context of the topic.

Topic: {topic_title}
Item title: {item_title}
Item excerpt: {item_excerpt}
Source: {source_name} (Tier {tier})

Return JSON only:
{{
  "classification": "claim|review|benchmark|discussion|hype|skeptical|neutral|announcement",
  "sentiment": "positive|negative|mixed|neutral",
  "excerpt": "Most relevant 1-2 sentences from item (verbatim, max 200 chars)"
}}

Classification guide:
- claim: makes specific capability or performance assertion
- review: hands-on evaluation or analysis
- benchmark: contains numeric performance data
- discussion: commentary, opinion, debate
- hype: uncritical enthusiasm, superlatives without evidence
- skeptical: challenges claims or identifies limitations
- neutral: factual reporting without stance
- announcement: official release notice"""
```

---

## `ground_ai/tiers.py`

```python
import json
from pathlib import Path
from functools import lru_cache

RATINGS_PATH = Path(__file__).parent / "data" / "source_ratings.json"


@lru_cache(maxsize=1)
def _load_ratings() -> dict:
    return json.loads(RATINGS_PATH.read_text(encoding="utf-8"))


def get_source_tier(source_name: str) -> dict | None:
    """Return full rating dict or None if not in source_ratings.json."""
    sources = {s["name"]: s for s in _load_ratings()["sources"]}
    return sources.get(source_name)


def auto_classify_unknown_source(source_name: str, sample_items: list[dict]) -> dict:
    """
    LLM-suggest tier for unknown source. Returns suggestion dict with for_human_review=True.
    Called when get_source_tier() returns None.
    Uses Groq llama-3.1-8b (summarising/classification tag → free-first).
    """
    # Build prompt from sample_items titles and content
    # Return: {name, tier_suggestion, factuality_suggestion, hype_suggestion, for_human_review: True}
```

---

## Integration with `briefing.py`

Add to the end of the main ingestion function in `briefing.py`:

```python
# Ground AI: detect topics after ingestion
try:
    from ground_ai.topics import detect_topics_from_recent_items
    result = detect_topics_from_recent_items(days=7)
    logger.info(f"Ground AI topics: {result}")
except Exception as e:
    logger.error(f"Ground AI topic detection failed: {e}")
    # Non-fatal: briefing continues regardless
```

Topic detection failure must never interrupt AiBriefing's core pipeline.

---

## Error handling

| Error | Behaviour |
|---|---|
| Chroma collection missing | Log warning, skip clustering, return empty result |
| LLM call fails | Retry once with exponential backoff (2s, 4s), then skip cluster |
| LLM returns malformed JSON | Log item IDs, skip cluster |
| Slug collision | Append `-2` suffix, re-check, max 5 attempts then hash suffix |
| `items` table empty | Early return `{topics_created: 0, items_classified: 0}` |
| Foreign key violation | Log + skip item; never crash the loop |

---

## HDBSCAN dependency

```
pip install hdbscan numpy scikit-learn
```

Add to `requirements.txt`:
```
hdbscan>=0.8.33
```

Fallback if `hdbscan` unavailable: use cosine similarity threshold clustering (simpler but less accurate). Implement as `_fallback_cluster()` using sklearn `AgglomerativeClustering`.

---

## Tunable parameters (keep in `ground_ai/config.py`)

```python
TOPIC_DETECTION_DAYS = 7
HDBSCAN_MIN_CLUSTER_SIZE = 3
HDBSCAN_MIN_SAMPLES = 2
TOPIC_MERGE_THRESHOLD = 0.85      # embedding similarity to merge into existing topic
NOISE_ASSIGNMENT_THRESHOLD = 0.75 # similarity to assign noise item to existing topic
CLUSTER_SAMPLE_SIZE = 5           # items to sample per cluster for LLM naming
```

These are tuned on manual eval (see Phase 10.1 in MASTER_SPEC). Adjust after first 100 topics.

---

## Definition of done

- [ ] `detect_topics_from_recent_items()` runs without error on existing `aibriefing.db`
- [ ] At least 20 topics created from 7 days of existing items
- [ ] Each topic has ≥ 3 items in `topic_items`
- [ ] `classification` and `sentiment` populated on > 80% of topic_items rows
- [ ] Unknown sources get auto-classified with `for_human_review: True`
- [ ] Topic detection failure does not crash `briefing.py`
- [ ] Manual spot-check: 5 topics reviewed, titles/descriptions sensible
