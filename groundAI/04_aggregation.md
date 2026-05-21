# Phase 4 — Aggregation Engine

**Routing:** `planning` tag → claude-sonnet-4-6 Medium (paid-first — computation design decisions)
**Effort:** Medium — score formula design requires reasoning; implementation is qwen2.5-coder (code_writing)
**Output:** `ground_ai/aggregator.py`, `ground_ai/predictions.py`

---

## Objective

For each topic, compute: per-tier breakdown, hype_score, practitioner_score, benchmark_score, hype_gap, blindspots. Cache results in the `topics` table row. Refresh incrementally on new items.

---

## `ground_ai/aggregator.py`

### Entry point

```python
def refresh_aggregations(updated_only: bool = True) -> dict:
    """
    Recompute scores for all topics (or only those updated since last refresh).
    Called from briefing.py after detect_topics_from_recent_items().
    Returns: {topics_refreshed: int}
    """

def aggregate_topic(topic_id: int) -> dict:
    """Compute full aggregation for one topic. Returns the aggregation dict."""
```

### Full aggregation algorithm

```python
def aggregate_topic(topic_id: int) -> dict:
    items = get_topic_items_with_source_tier(topic_id)
    # items: list of {item_id, source_name, tier, classification, sentiment, relevance_score, published_at}

    by_tier = group_by_tier(items)           # dict[int, list[item]]

    hype_score        = compute_hype_score(items, by_tier)
    practitioner_score = compute_practitioner_score(items, by_tier)
    benchmark_score   = compute_benchmark_score(items, by_tier)
    hype_gap          = hype_score - practitioner_score
    blindspots        = detect_blindspots(by_tier)

    UPDATE topics SET
        hype_score = hype_score,
        practitioner_score = practitioner_score,
        benchmark_score = benchmark_score,
        hype_gap = hype_gap,
        last_updated_at = NOW()
    WHERE id = topic_id

    return {
        "topic_id": topic_id,
        "by_tier": {tier: summarise_tier(items) for tier, items in by_tier.items()},
        "hype_score": hype_score,
        "practitioner_score": practitioner_score,
        "benchmark_score": benchmark_score,
        "hype_gap": hype_gap,
        "blindspots": blindspots,
    }
```

---

## Score formulas

### hype_score

Measures uncritical enthusiasm from high-distribution, low-verification sources.

```
hype_score = (
    (tier_7_item_count / max(total_items, 1)) * 0.5     # volume weight
    + positive_sentiment_ratio_tier7 * 0.3               # positive skew
    + hype_classification_ratio * 0.2                    # explicit "hype" labels
) * 10  → normalised to 0–10
```

Where:
- `tier_7_item_count` = items from Tier 7 sources (influencer/social)
- `positive_sentiment_ratio_tier7` = % of Tier 7 items with sentiment = 'positive'
- `hype_classification_ratio` = % of all items classified as 'hype'

Cap at 10. If Tier 7 item count = 0, hype_score = 0.

### practitioner_score

Measures community practitioner sentiment (hands-on users, not researchers or hype).

```
practitioner_score = (
    sentiment_score_tier6 * 0.6     # r/LocalLLaMA, HN, GitHub
    + sentiment_score_tier4 * 0.3   # curator newsletters (practitioner voice)
    + review_ratio * 0.1            # % of items classified as 'review'
) * 10  → normalised to 0–10
```

Where:
- `sentiment_score_tierX` = (positive_count - negative_count) / total_tierX_items
  Rescaled from [-1, 1] to [0, 1] before weighting
- `review_ratio` = % of items with classification = 'review'

If both Tier 6 and Tier 4 have 0 items, return None (insufficient data). Show "No practitioner signal yet" in UI.

### benchmark_score

Objective performance signal. Separate from hype/practitioner — a pure numeric track.

```
benchmark_score = avg(tier_2_item_count > 0 ? extracted_benchmark_values : None)
```

Phase 1 implementation: simply track `tier_2_item_count` and flag "Has benchmark coverage". Numerical extraction deferred to v2. Score = `min(tier_2_item_count, 5) / 5 * 10` (presence proxy).

### hype_gap

```
hype_gap = hype_score - practitioner_score
```

Interpretation:
- `> 4`: Significant gap — hype far exceeds practitioner sentiment
- `2–4`: Moderate gap — worth noting
- `-2–2`: Roughly aligned — hype matches practitioner view
- `< -2`: Contrarian signal — practitioners more positive than influencer narrative

### blindspots

```python
def detect_blindspots(by_tier: dict[int, list]) -> list[str]:
    """
    Returns list of human-readable blindspot strings.
    A blindspot = a tier with notably low coverage relative to total items.
    """
    total = sum(len(v) for v in by_tier.values())
    if total < 5:
        return []

    blindspots = []
    # Tier 2 (benchmarks) absent when Tier 1 (primary research) has ≥ 3 items
    if len(by_tier.get(1, [])) >= 3 and len(by_tier.get(2, [])) == 0:
        blindspots.append("No benchmark coverage despite primary source activity")

    # Tier 6 (community) absent when Tier 7 (social) is dominant
    if len(by_tier.get(7, [])) > len(by_tier.get(6, [])) * 3:
        blindspots.append("Heavy social coverage but weak practitioner signal")

    # Tier 8 (policy) absent for high-impact topics (heuristic: item_count > 20)
    if total > 20 and len(by_tier.get(8, [])) == 0:
        blindspots.append("No policy or safety coverage")

    return blindspots
```

---

## Per-tier summary (for topic page)

```python
def summarise_tier(items: list[dict]) -> dict:
    return {
        "count": len(items),
        "sentiment_breakdown": {
            "positive": sum(1 for i in items if i["sentiment"] == "positive"),
            "negative": sum(1 for i in items if i["sentiment"] == "negative"),
            "mixed": sum(1 for i in items if i["sentiment"] == "mixed"),
            "neutral": sum(1 for i in items if i["sentiment"] == "neutral"),
        },
        "top_items": sorted(items, key=lambda i: i["relevance_score"], reverse=True)[:3],
        "classification_counts": Counter(i["classification"] for i in items),
    }
```

---

## `ground_ai/predictions.py`

```python
PREDICTION_EXTRACTION_PROMPT = """Extract specific verifiable predictions from this AI content.

A prediction = a statement of the form "X will Y [by/within Z]" or "X cannot/will not Y".
Only extract predictions that are:
1. Specific (not vague aspirations)
2. About AI capabilities, timelines, or real-world impact
3. Made by the author of the content (not quotes from others)

Content:
{text}

Source: {source_name} (Tier {tier})

Return JSON array (empty array if no predictions):
[
  {{
    "text": "verbatim prediction text",
    "claim_type": "capability|timeline|impact|displacement",
    "verifiability": "verifiable|partially|unverifiable"
  }}
]"""


def extract_predictions_from_item(item: dict, topic_id: int) -> list[dict]:
    """
    LLM extracts predictions from item content.
    Only runs for Tier 1–5 items (primary, journalism, newsletters, podcasts).
    Tier 6–7 rarely contain attributable predictions worth tracking.
    """
```

Verification is manual for v1. Admin reviews `predictions WHERE outcome='pending'` monthly.

---

## Incremental refresh logic

```python
def refresh_aggregations(updated_only: bool = True):
    if updated_only:
        # Only refresh topics where last_updated_at > last aggregation run
        topics = get_topics_updated_since(last_refresh_timestamp())
    else:
        topics = get_all_active_topics()

    for topic in topics:
        aggregate_topic(topic.id)
    
    save_refresh_timestamp()
```

Refresh timestamp stored in a `ground_ai_state` key-value table (one row):
```sql
CREATE TABLE IF NOT EXISTS ground_ai_state (
    key TEXT PRIMARY KEY,
    value TEXT
);
```

---

## Score edge cases

| Case | Handling |
|---|---|
| Topic has 0 items in Tier 6/7 | hype_score = 0, practitioner_score = None |
| All items from Tier 1 only | Show scores as provisional, note "Early coverage — primary sources only" |
| Sentiment all 'neutral' | practitioner_score = 5.0 (midpoint — neither positive nor negative) |
| Item without tier (unknown source) | Exclude from score computation; count separately as "unrated" |
| hype_gap is negative | Valid — means practitioners rate it higher than social hype |

---

## Integration with `briefing.py`

```python
# After detect_topics_from_recent_items():
from ground_ai.aggregator import refresh_aggregations
refresh_aggregations(updated_only=True)
```

Both calls wrapped in try/except. Aggregation failure does not interrupt briefing.

---

## Definition of done

- [ ] `aggregate_topic()` computes all 4 scores without error on test topics
- [ ] Scores are deterministic (same input → same output)
- [ ] `hype_gap` is stored in `topics` table and queryable
- [ ] `blindspots` detects at least the "no benchmark coverage" case correctly
- [ ] `extract_predictions_from_item()` extracts ≥ 1 prediction from a known prediction-heavy item
- [ ] Incremental refresh only touches updated topics (verify via query count)
- [ ] Spot check 10 topics: do scores feel right?
