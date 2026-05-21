# Phase 11 - Search, Browse Filters, Hype Meter Polish

**Routing:** `execution` tag → claude-haiku-4-5 Low (executing locked spec; plan fully defined here)
**Effort:** Low — spec is locked, no design decisions; just implementation
**Output:** Upgraded search (embedding-based), browse filters, polished hype meter visual

---

## Objective

Upgrade the Phase 5 MVP plus Phase 6-8 intelligence layers from naive text search to embedding search over `coverage_items`. Add filter/sort controls to browse page. Polish the hype meter visual with animation and threshold labels.

---

## 1. Embedding search

### Replace naive LIKE search in `search.py`

Phase 5 placeholder:
```python
# Phase 5 naive:
WHERE topics.title LIKE '%' || ? || '%'
```

Phase 11 replacement - use existing AiBriefing Chroma collection:

```python
# ground_ai_web/routes/search.py

from chromadb import PersistentClient
from pathlib import Path

CHROMA_PATH = Path(__file__).parent.parent.parent / ".chroma_db"


def semantic_search_topics(query: str, limit: int = 10) -> list[dict]:
    """
    1. Embed the query using the same model AiBriefing uses
    2. Query Chroma for nearest items
    3. JOIN with topic_items via coverage_item_id to find which topics those items belong to
    4. Return distinct topics, ranked by max relevance score
    """
    client = PersistentClient(path=str(CHROMA_PATH))
    collection = client.get_collection("briefing_items")

    results = collection.query(
        query_texts=[query],
        n_results=50,
        include=["distances", "metadatas"]
    )

    coverage_item_ids = [int(m["coverage_item_id"]) for m in results["metadatas"][0] if "coverage_item_id" in m]
    distances = results["distances"][0]

    with get_db() as db:
        topics = get_topics_for_coverage_items(db, coverage_item_ids, distances)

    return topics[:limit]
```

Fallback: if Chroma unavailable or query fails, fall back silently to LIKE search. Log warning.

### Search results template update (`search.html`)

```html
{# Add below query input: #}
<p class="text-sm text-gray-500 mt-2">
  {% if results %}
    {{ results|length }} topic{% if results|length != 1 %}s{% endif %} found
  {% else %}
    No topics found for "{{ query }}"
  {% endif %}
</p>

{# Results list uses topic_card.html component (already built) #}
{% for topic in results %}
  {% include "components/topic_card.html" %}
{% endfor %}
```

---

## 2. Browse filters

### Add to `GET /topics` route

```python
# ground_ai_web/routes/browse.py

# Query params (extend Phase 5):
#   category: model_release|tool|paper|claim|announcement|benchmark|all  (default: all)
#   sort: recent|hype_gap|item_count|hype_score  (default: recent)
#   hype_gap_min: float  (e.g. 3.0 — only show topics with gap ≥ this)
#   page: int (default: 1)

SORT_OPTIONS = {
    "recent": "last_updated_at DESC",
    "hype_gap": "hype_gap DESC",
    "item_count": "item_count DESC",
    "hype_score": "hype_score DESC",
}
```

### Browse template filter bar (`browse.html`)

```html
{# Filter bar — uses HTMX for no-reload filtering #}
<div class="flex flex-wrap gap-2 mb-6" 
     hx-get="/topics"
     hx-target="#topic-list"
     hx-trigger="change"
     hx-include="[name='category'],[name='sort'],[name='hype_gap_min']">

  {# Category pills #}
  <select name="category" class="bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 text-sm">
    <option value="all">All categories</option>
    <option value="model_release" {% if category == 'model_release' %}selected{% endif %}>Model releases</option>
    <option value="tool" {% if category == 'tool' %}selected{% endif %}>Tools</option>
    <option value="paper" {% if category == 'paper' %}selected{% endif %}>Papers</option>
    <option value="claim" {% if category == 'claim' %}selected{% endif %}>Claims</option>
    <option value="announcement" {% if category == 'announcement' %}selected{% endif %}>Announcements</option>
    <option value="benchmark" {% if category == 'benchmark' %}selected{% endif %}>Benchmarks</option>
  </select>

  {# Sort #}
  <select name="sort" class="bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 text-sm">
    <option value="recent" {% if sort == 'recent' %}selected{% endif %}>Most recent</option>
    <option value="hype_gap" {% if sort == 'hype_gap' %}selected{% endif %}>Biggest hype gap</option>
    <option value="item_count" {% if sort == 'item_count' %}selected{% endif %}>Most coverage</option>
    <option value="hype_score" {% if sort == 'hype_score' %}selected{% endif %}>Highest hype</option>
  </select>

  {# Hype gap filter #}
  <select name="hype_gap_min" class="bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 text-sm">
    <option value="">Any gap</option>
    <option value="2" {% if hype_gap_min == 2 %}selected{% endif %}>Gap ≥ 2</option>
    <option value="4" {% if hype_gap_min == 4 %}selected{% endif %}>Gap ≥ 4 (significant)</option>
  </select>
</div>

<div id="topic-list" class="grid gap-3 sm:grid-cols-2">
  {% for topic in topics %}
    {% include "components/topic_card.html" %}
  {% endfor %}
</div>
```

Note: HTMX partial response — when triggered by filter change, the route returns only the `#topic-list` div contents (check `HX-Request` header).

---

## 3. Hype meter polish

### Animated bars (`components/hype_meter.html` — replace Phase 5 version)

```html
{# Adds CSS animation on load, threshold labels, and "no data" fallback #}
<div class="my-6" x-data>
  {% if hype_score is not none and practitioner_score is not none %}

  <div class="flex gap-6 items-stretch">

    {# Hype bar #}
    <div class="flex-1">
      <div class="flex justify-between items-center mb-1">
        <span class="text-xs uppercase tracking-widest text-orange-400">Hype</span>
        <span class="text-sm text-orange-300 font-mono">{{ "%.1f"|format(hype_score) }}/10</span>
      </div>
      <div class="h-5 bg-gray-800 rounded-full overflow-hidden">
        <div class="h-full rounded-full transition-all duration-700 ease-out
                    {% if hype_score >= 7 %}bg-red-500
                    {% elif hype_score >= 4 %}bg-orange-500
                    {% else %}bg-yellow-600{% endif %}"
             style="width: 0%"
             data-target-width="{{ hype_score * 10 }}%"
             data-animate-width>
        </div>
      </div>
      <div class="flex justify-between text-xs text-gray-600 mt-1">
        <span>Low</span><span>Moderate</span><span>High</span>
      </div>
    </div>

    {# Reality bar #}
    <div class="flex-1">
      <div class="flex justify-between items-center mb-1">
        <span class="text-xs uppercase tracking-widest text-emerald-400">Reality</span>
        <span class="text-sm text-emerald-300 font-mono">{{ "%.1f"|format(practitioner_score) }}/10</span>
      </div>
      <div class="h-5 bg-gray-800 rounded-full overflow-hidden">
        <div class="h-full rounded-full transition-all duration-700 ease-out
                    {% if practitioner_score >= 7 %}bg-emerald-400
                    {% elif practitioner_score >= 4 %}bg-emerald-500
                    {% else %}bg-emerald-700{% endif %}"
             style="width: 0%"
             data-target-width="{{ practitioner_score * 10 }}%"
             data-animate-width>
        </div>
      </div>
      <div class="flex justify-between text-xs text-gray-600 mt-1">
        <span>Skeptical</span><span>Neutral</span><span>Positive</span>
      </div>
    </div>
  </div>

  {# Gap callout #}
  <div class="mt-4 p-3 rounded-lg
              {% if hype_gap > 4 %}bg-red-950 border border-red-800 text-red-300
              {% elif hype_gap > 2 %}bg-yellow-950 border border-yellow-800 text-yellow-300
              {% elif hype_gap < -2 %}bg-blue-950 border border-blue-800 text-blue-300
              {% else %}bg-gray-800 border border-gray-700 text-gray-400{% endif %}">
    {% if hype_gap > 4 %}
      ⚠ <strong>Significant hype gap ({{ "%.1f"|format(hype_gap) }})</strong> — social enthusiasm far exceeds practitioner reality
    {% elif hype_gap > 2 %}
      ↑ Moderate hype gap ({{ "%.1f"|format(hype_gap) }}) — more enthusiastic online than in practice
    {% elif hype_gap < -2 %}
      ↓ Practitioners more positive ({{ "%.1f"|format(hype_gap|abs) }}) than the hype narrative suggests
    {% else %}
      ✓ Hype and practitioner sentiment broadly aligned
    {% endif %}
  </div>

  {% else %}
  <div class="text-gray-500 text-sm italic">
    Not enough signal to compute scores yet — check back as more sources cover this topic.
  </div>
  {% endif %}
</div>

<script>
  // Animate bars on load
  document.querySelectorAll('[data-animate-width]').forEach(el => {
    requestAnimationFrame(() => {
      el.style.width = el.dataset.targetWidth;
    });
  });
</script>
```

---

## 4. Pagination for browse and search

```python
PAGE_SIZE = 20

def paginate(query: str, params: tuple, page: int, db) -> dict:
    offset = (page - 1) * PAGE_SIZE
    total = db.execute(f"SELECT COUNT(*) FROM ({query})", params).fetchone()[0]
    rows = db.execute(f"{query} LIMIT ? OFFSET ?", (*params, PAGE_SIZE, offset)).fetchall()
    return {
        "items": rows,
        "total": total,
        "page": page,
        "page_size": PAGE_SIZE,
        "total_pages": (total + PAGE_SIZE - 1) // PAGE_SIZE,
    }
```

Pagination controls in templates — simple prev/next with page numbers.

---

## Definition of done

- [ ] Search returns semantic results (not just title matches) — test with "small reasoning model" → should return Gemma/Phi topics
- [ ] Browse filters work without full page reload (HTMX partial response confirmed in Network tab)
- [ ] Hype meter bars animate on page load
- [ ] Hype gap callout shows correct color tier (red/yellow/blue/grey)
- [ ] "No data" state renders cleanly when scores are None
- [ ] Browse pagination works at page 2+
- [ ] No regression on Phase 5 routes
