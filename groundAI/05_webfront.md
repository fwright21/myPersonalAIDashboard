# Phase 5 — FastAPI Webfront MVP

**Routing:** `system_design` tag → claude-sonnet-4-6 Medium + ui-ux-pro-max (paid-first)
**Effort:** Medium
**Output:** `ground_ai_web/` — full FastAPI app running locally

---

## Design language

Dark theme. Data-dense but scannable. Ground News mechanic: source coverage visible at a glance, hype gap inline with the topic — not buried in a meter below the fold.

**Tier colours (consistent across every component):**

| Tier | Name | Tailwind token | Hex |
|---|---|---|---|
| 1 | Primary research | `indigo-500` | #6366f1 |
| 2 | Benchmarks | `cyan-500` | #06b6d4 |
| 3 | Journalism | `blue-500` | #3b82f6 |
| 4 | Newsletters | `violet-500` | #8b5cf6 |
| 5 | Podcasts | `purple-500` | #a855f7 |
| 6 | Community | `emerald-500` | #10b981 |
| 7 | Social/Influencer | `orange-500` | #f97316 |
| 8 | Policy/Safety | `slate-400` | #94a3b8 |

**Hype gap badge colours:**

| Value | Label | Tailwind |
|---|---|---|
| > 4 | SIGNIFICANT | `red-400` bg `red-950` |
| 2–4 | MODERATE | `amber-400` bg `amber-950` |
| −2–2 | ALIGNED | `emerald-400` bg `emerald-950` |
| < −2 | CONTRARIAN | `blue-400` bg `blue-950` |

---

## File structure

```
AiBriefing/
└── ground_ai_web/
    ├── app.py
    ├── db.py
    ├── queries.py
    ├── routes/
    │   ├── __init__.py
    │   ├── home.py
    │   ├── topic.py
    │   ├── browse.py
    │   ├── sources.py
    │   ├── search.py
    │   └── api.py
    ├── templates/
    │   ├── base.html
    │   ├── home.html
    │   ├── topic.html
    │   ├── browse.html
    │   ├── sources.html
    │   ├── search.html
    │   ├── about.html
    │   └── components/
    │       ├── nav.html
    │       ├── coverage_bar.html        ← Ground News bar
    │       ├── hype_gap_badge.html      ← inline gap indicator
    │       ├── tier_row.html            ← one tier in breakdown
    │       ├── source_pill.html
    │       ├── topic_card.html
    │       └── blindspot.html
    └── static/
        ├── css/tailwind.css
        └── js/htmx.min.js
```

---

## `ground_ai_web/app.py`

```python
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path
from ground_ai_web.routes import home, topic, browse, sources, search, api

app = FastAPI(title="Ground AI", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.include_router(home.router)
app.include_router(topic.router)
app.include_router(browse.router)
app.include_router(sources.router)
app.include_router(search.router)
app.include_router(api.router, prefix="/api")

@app.get("/health")
async def health():
    from ground_ai_web.db import get_db
    with get_db() as db:
        count = db.execute("SELECT COUNT(*) FROM topics WHERE status='active'").fetchone()[0]
    return {"status": "ok", "active_topics": count}
```

---

## `ground_ai_web/db.py`

```python
import sqlite3
from pathlib import Path
from contextlib import contextmanager
import os

DB_PATH = Path(os.getenv("DB_PATH", Path(__file__).parent.parent / "aibriefing.db"))

@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    try:
        yield conn
    finally:
        conn.close()
```

---

## Topic page — Ground News layout

This is the heart of the product. Three zones stacked vertically:

```
┌─────────────────────────────────────────────────────┐
│  ZONE 1: HEADER                                     │
│  Category pill · Entity · Age                       │
│  Topic title (large)                                │
│  Hype gap badge · source count · last updated       │
├─────────────────────────────────────────────────────┤
│  ZONE 2: COVERAGE MAP (the Ground News bar)         │
│  Horizontal proportional bar, one segment per tier  │
│  Below bar: tier labels + counts                    │
├─────────────────────────────────────────────────────┤
│  ZONE 3: SOURCE BREAKDOWN                           │
│  One row per tier (visible, not hidden)             │
│  Source pills inline · top excerpt visible          │
│  Expand for all items in that tier                  │
├─────────────────────────────────────────────────────┤
│  ZONE 4: BLINDSPOT + PREDICTIONS (if any)           │
└─────────────────────────────────────────────────────┘
```

### `templates/topic.html`

```html
{% extends "base.html" %}
{% block title %}{{ topic.title }} — Ground AI{% endblock %}

{% block content %}
{# ── ZONE 1: HEADER ── #}
<div class="mb-6">
  <div class="flex items-center gap-2 mb-2 text-sm">
    <span class="px-2 py-0.5 rounded-full bg-gray-800 text-gray-400 uppercase tracking-wide text-xs font-medium">
      {{ topic.category.replace('_', ' ') }}
    </span>
    {% if topic.entity %}
    <span class="text-gray-500">·</span>
    <span class="text-gray-400">{{ topic.entity }}</span>
    {% endif %}
    <span class="text-gray-500">·</span>
    <span class="text-gray-500 text-xs">{{ topic.last_updated_at | timeago }}</span>
  </div>

  <h1 class="text-3xl font-bold text-white leading-tight mb-3">{{ topic.title }}</h1>

  <div class="flex flex-wrap items-center gap-3">
    {# Inline hype gap badge — the headline number #}
    {% include "components/hype_gap_badge.html" %}
    <span class="text-gray-500 text-sm">{{ topic.item_count }} sources</span>
    {% if topic.description %}
    <p class="w-full text-gray-400 text-sm mt-1">{{ topic.description }}</p>
    {% endif %}
  </div>
</div>

{# ── ZONE 2: COVERAGE MAP ── #}
{% include "components/coverage_bar.html" %}

{# ── ZONE 3: SOURCE BREAKDOWN ── #}
<div class="mt-8 space-y-1">
  {% for tier_num in range(1, 9) %}
    {% set tier_data = aggregation.by_tier.get(tier_num) %}
    {% if tier_data and tier_data.count > 0 %}
      {% include "components/tier_row.html" %}
    {% endif %}
  {% endfor %}
</div>

{# ── ZONE 4: BLINDSPOT + PREDICTIONS ── #}
{% if aggregation.blindspots %}
{% include "components/blindspot.html" %}
{% endif %}

{% if predictions %}
<div class="mt-8">
  <h2 class="text-sm uppercase tracking-widest text-gray-500 mb-3">Aged Predictions</h2>
  <div class="space-y-2">
    {% for p in predictions %}
    <div class="bg-gray-900 rounded-lg p-4 border border-gray-800">
      <p class="text-gray-200 text-sm">"{{ p.text }}"</p>
      <div class="flex items-center gap-2 mt-2 text-xs text-gray-500">
        <span class="px-1.5 py-0.5 rounded bg-gray-800">{{ p.claim_type }}</span>
        <span class="px-1.5 py-0.5 rounded
          {% if p.outcome == 'borne_out' %}bg-emerald-950 text-emerald-400
          {% elif p.outcome == 'contradicted' %}bg-red-950 text-red-400
          {% else %}bg-gray-800 text-gray-500{% endif %}">
          {{ p.outcome }}
        </span>
        <span>{{ p.made_at | dateformat }}</span>
      </div>
    </div>
    {% endfor %}
  </div>
</div>
{% endif %}

{% endblock %}
```

---

## Components

### `components/coverage_bar.html`

The Ground News bar. Proportional horizontal segments, one per tier that has coverage.

```html
{# context: aggregation.by_tier, topic.item_count #}
{% set tier_colors = {
  1: '#6366f1', 2: '#06b6d4', 3: '#3b82f6', 4: '#8b5cf6',
  5: '#a855f7', 6: '#10b981', 7: '#f97316', 8: '#94a3b8'
} %}
{% set tier_names = {
  1: 'Primary', 2: 'Benchmarks', 3: 'Journalism', 4: 'Newsletters',
  5: 'Podcasts', 6: 'Community', 7: 'Social', 8: 'Policy'
} %}

<div class="my-6">
  {# The bar #}
  <div class="flex h-6 rounded-lg overflow-hidden gap-px bg-gray-950">
    {% for tier_num in range(1, 9) %}
    {% set tier_data = aggregation.by_tier.get(tier_num) %}
    {% if tier_data and tier_data.count > 0 %}
    {% set pct = (tier_data.count / topic.item_count * 100) | round(1) %}
    <div class="h-full transition-all duration-500 hover:opacity-80 cursor-default relative group"
         style="width: {{ pct }}%; background: {{ tier_colors[tier_num] }};"
         title="{{ tier_names[tier_num] }}: {{ tier_data.count }} sources">
      {# Tooltip on hover #}
      <div class="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 pointer-events-none z-10">
        {{ tier_names[tier_num] }} · {{ tier_data.count }}
      </div>
    </div>
    {% endif %}
    {% endfor %}
  </div>

  {# Labels below bar #}
  <div class="flex mt-2 gap-3 flex-wrap">
    {% for tier_num in range(1, 9) %}
    {% set tier_data = aggregation.by_tier.get(tier_num) %}
    {% if tier_data and tier_data.count > 0 %}
    <div class="flex items-center gap-1.5 text-xs">
      <span class="inline-block w-2.5 h-2.5 rounded-sm flex-shrink-0"
            style="background: {{ tier_colors[tier_num] }};"></span>
      <span class="text-gray-400">{{ tier_names[tier_num] }}</span>
      <span class="text-gray-600">{{ tier_data.count }}</span>
    </div>
    {% endif %}
    {% endfor %}
  </div>
</div>
```

### `components/hype_gap_badge.html`

Inline badge next to title. The headline number.

```html
{# context: topic.hype_gap, topic.hype_score, topic.practitioner_score #}
{% if topic.hype_gap is not none %}
{% set gap = topic.hype_gap %}
<div class="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-medium
  {% if gap > 4 %}bg-red-950 border border-red-800 text-red-300
  {% elif gap > 2 %}bg-amber-950 border border-amber-800 text-amber-300
  {% elif gap < -2 %}bg-blue-950 border border-blue-800 text-blue-300
  {% else %}bg-emerald-950 border border-emerald-800 text-emerald-300{% endif %}">
  <span class="font-mono font-bold text-base">
    {% if gap > 0 %}+{% endif %}{{ "%.1f"|format(gap) }}
  </span>
  <span class="text-xs font-normal opacity-80">
    {% if gap > 4 %}SIGNIFICANT HYPE
    {% elif gap > 2 %}MODERATE HYPE
    {% elif gap < -2 %}CONTRARIAN
    {% else %}ALIGNED{% endif %}
  </span>
</div>

{# Mini score comparison — shown inline #}
{% if topic.hype_score is not none and topic.practitioner_score is not none %}
<div class="inline-flex items-center gap-1.5 text-xs text-gray-500">
  <span class="text-orange-400">Hype {{ "%.1f"|format(topic.hype_score) }}</span>
  <span>vs</span>
  <span class="text-emerald-400">Reality {{ "%.1f"|format(topic.practitioner_score) }}</span>
</div>
{% endif %}
{% endif %}
```

### `components/tier_row.html`

One tier in the breakdown. Source pills visible immediately — no click to expand required for top items. Expand for all.

```html
{# context: tier_num, tier_data, tier_colors, tier_names #}
{% set color = tier_colors[tier_num] %}
{% set name = tier_names[tier_num] %}

<details class="group rounded-xl overflow-hidden" {% if tier_data.count <= 3 %}open{% endif %}>
  <summary class="flex items-center gap-3 px-4 py-3 cursor-pointer
                  bg-gray-900 hover:bg-gray-800 transition-colors list-none">
    {# Tier colour indicator #}
    <span class="w-1 h-6 rounded-full flex-shrink-0" style="background: {{ color }};"></span>

    {# Name + count #}
    <span class="font-medium text-gray-200 text-sm">{{ name }}</span>
    <span class="text-xs text-gray-500 bg-gray-800 px-1.5 py-0.5 rounded-full">{{ tier_data.count }}</span>

    {# Sentiment mini-bar #}
    {% set pos = tier_data.sentiment_breakdown.positive %}
    {% set neg = tier_data.sentiment_breakdown.negative %}
    {% set total = tier_data.count %}
    {% if total > 0 %}
    <div class="flex-1 max-w-24 h-1.5 bg-gray-800 rounded-full overflow-hidden hidden sm:block">
      <div class="h-full bg-emerald-500 rounded-full"
           style="width: {{ (pos / total * 100)|round }}%"></div>
    </div>
    <span class="text-xs text-gray-600 hidden sm:inline">
      {% if pos > neg %}{{ pos }} positive{% elif neg > pos %}{{ neg }} negative{% else %}mixed{% endif %}
    </span>
    {% endif %}

    {# Source pills — always visible, top 3 #}
    <div class="flex gap-1.5 flex-wrap ml-auto">
      {% for item in tier_data.top_items[:3] %}
      {% include "components/source_pill.html" %}
      {% endfor %}
      {% if tier_data.count > 3 %}
      <span class="text-xs text-gray-600 self-center">+{{ tier_data.count - 3 }}</span>
      {% endif %}
    </div>

    <svg class="w-4 h-4 text-gray-600 flex-shrink-0 transition-transform group-open:rotate-180"
         fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/>
    </svg>
  </summary>

  {# Expanded: all items with excerpt #}
  <div class="bg-gray-900 border-t border-gray-800 divide-y divide-gray-800">
    {% for item in tier_data.top_items %}
    <div class="px-4 py-3 flex gap-3 items-start hover:bg-gray-850 transition-colors">
      <span class="w-1 self-stretch rounded-full flex-shrink-0 opacity-40"
            style="background: {{ color }};"></span>
      <div class="min-w-0 flex-1">
        <a href="{{ item.url }}" target="_blank" rel="noopener"
           class="text-sm text-blue-400 hover:text-blue-300 hover:underline font-medium leading-snug line-clamp-2">
          {{ item.title }}
        </a>
        {% if item.excerpt %}
        <p class="text-gray-500 text-xs mt-1 leading-relaxed line-clamp-2">{{ item.excerpt }}</p>
        {% endif %}
        <div class="flex items-center gap-2 mt-1.5">
          <span class="text-xs text-gray-600">{{ item.source_name }}</span>
          {% if item.classification %}
          <span class="text-xs px-1.5 py-0.5 rounded bg-gray-800 text-gray-500">{{ item.classification }}</span>
          {% endif %}
          {% if item.sentiment == 'positive' %}
          <span class="text-xs text-emerald-600">↑ positive</span>
          {% elif item.sentiment == 'negative' %}
          <span class="text-xs text-red-600">↓ negative</span>
          {% elif item.sentiment == 'skeptical' %}
          <span class="text-xs text-amber-600">⚠ skeptical</span>
          {% endif %}
        </div>
      </div>
    </div>
    {% endfor %}
  </div>
</details>
```

### `components/source_pill.html`

```html
{# context: item (with source_name, url) #}
<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-gray-800
             text-gray-400 text-xs border border-gray-700 whitespace-nowrap">
  <img src="https://www.google.com/s2/favicons?domain={{ item.url | domain }}&sz=16"
       class="w-3 h-3 rounded-sm opacity-70" loading="lazy"
       onerror="this.style.display='none'" alt="">
  {{ item.source_name | truncate(20) }}
</span>
```

### `components/blindspot.html`

```html
{# context: aggregation.blindspots (list of strings) #}
<div class="mt-6 p-4 rounded-xl border border-amber-900 bg-amber-950/40">
  <div class="flex items-start gap-2">
    <svg class="w-4 h-4 text-amber-500 mt-0.5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
            d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
    </svg>
    <div>
      <div class="text-amber-400 text-sm font-medium mb-1">
        Coverage gap{% if aggregation.blindspots|length > 1 %}s{% endif %}
      </div>
      <ul class="space-y-0.5">
        {% for b in aggregation.blindspots %}
        <li class="text-amber-300/70 text-sm">{{ b }}</li>
        {% endfor %}
      </ul>
    </div>
  </div>
</div>
```

---

## `templates/base.html`

```html
<!DOCTYPE html>
<html lang="en" class="bg-gray-950 text-gray-100 antialiased">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{% block title %}Ground AI{% endblock %}</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {
      theme: {
        extend: {
          colors: { 'gray-850': '#1a1f2e' }
        }
      }
    }
  </script>
  <script src="/static/js/htmx.min.js" defer></script>
</head>
<body class="min-h-dvh flex flex-col">
  {% include "components/nav.html" %}
  <main class="flex-1 max-w-4xl mx-auto w-full px-4 py-8">
    {% block content %}{% endblock %}
  </main>
  <footer class="border-t border-gray-800 py-6 text-center text-gray-600 text-sm">
    Ground AI ·
    <a href="/about" class="hover:text-gray-400 transition-colors">Methodology</a> ·
    <a href="/sources" class="hover:text-gray-400 transition-colors">Sources</a>
  </footer>
</body>
</html>
```

---

## `templates/components/topic_card.html`

Used on home + browse. Coverage bar in miniature. Hype gap badge prominent.

```html
{# context: topic #}
<a href="/topic/{{ topic.slug }}"
   class="block bg-gray-900 hover:bg-gray-800 rounded-xl p-4 transition-colors border border-gray-800 hover:border-gray-700">

  {# Top row: category + gap badge #}
  <div class="flex items-start justify-between gap-3 mb-2">
    <div class="min-w-0">
      <span class="text-xs text-gray-500 uppercase tracking-wide">{{ topic.category.replace('_',' ') }}</span>
      {% if topic.entity %}
      <span class="text-gray-600 text-xs ml-1">· {{ topic.entity }}</span>
      {% endif %}
    </div>
    {% if topic.hype_gap is not none %}
    <div class="flex-shrink-0 text-right">
      <div class="font-mono font-bold text-sm
        {% if topic.hype_gap > 4 %}text-red-400
        {% elif topic.hype_gap > 2 %}text-amber-400
        {% elif topic.hype_gap < -2 %}text-blue-400
        {% else %}text-emerald-400{% endif %}">
        {% if topic.hype_gap > 0 %}+{% endif %}{{ "%.1f"|format(topic.hype_gap) }}
      </div>
      <div class="text-xs text-gray-600">gap</div>
    </div>
    {% endif %}
  </div>

  <h3 class="font-semibold text-gray-100 leading-snug mb-3">{{ topic.title }}</h3>

  {# Mini coverage bar #}
  {% if topic.tier_counts %}
  <div class="flex h-1.5 rounded-full overflow-hidden gap-px">
    {% set tier_colors_hex = {1:'#6366f1',2:'#06b6d4',3:'#3b82f6',4:'#8b5cf6',5:'#a855f7',6:'#10b981',7:'#f97316',8:'#94a3b8'} %}
    {% for tier_num, count in topic.tier_counts.items() if count > 0 %}
    <div class="h-full" style="flex: {{ count }}; background: {{ tier_colors_hex[tier_num] }};"></div>
    {% endfor %}
  </div>
  {% endif %}

  <div class="text-xs text-gray-600 mt-2">{{ topic.item_count }} sources</div>
</a>
```

---

## Routes

### `routes/topic.py`

```python
@router.get("/topic/{slug}")
async def topic_page(request: Request, slug: str):
    with get_db() as db:
        topic = db.execute(
            "SELECT * FROM topics WHERE slug = ? AND status = 'active'", (slug,)
        ).fetchone()
        if not topic:
            raise HTTPException(404)

        aggregation = get_topic_aggregation(db, topic["id"])
        predictions = db.execute(
            "SELECT * FROM predictions WHERE topic_id = ? ORDER BY made_at DESC LIMIT 5",
            (topic["id"],)
        ).fetchall()

    return templates.TemplateResponse("topic.html", {
        "request": request,
        "topic": topic,
        "aggregation": aggregation,
        "predictions": predictions,
        "tier_colors": TIER_COLORS,
        "tier_names": TIER_NAMES,
    })
```

### `routes/home.py`

```python
# 3 sections: trending (item_count last 48h), biggest gaps, recent releases
@router.get("/")
async def home(request: Request):
    with get_db() as db:
        trending = db.execute("""
            SELECT t.*, (
                SELECT COUNT(*) FROM topic_items ti
                JOIN items i ON ti.item_id = i.id
                WHERE ti.topic_id = t.id
                AND i.published_at > datetime('now', '-48 hours')
            ) as recent_count
            FROM topics t WHERE t.status = 'active'
            ORDER BY recent_count DESC LIMIT 6
        """).fetchall()

        biggest_gaps = db.execute("""
            SELECT * FROM topics WHERE status='active' AND hype_gap IS NOT NULL
            AND item_count >= 5
            ORDER BY hype_gap DESC LIMIT 6
        """).fetchall()

        recent_releases = db.execute("""
            SELECT * FROM topics WHERE status='active' AND category='model_release'
            ORDER BY first_detected_at DESC LIMIT 6
        """).fetchall()

    return templates.TemplateResponse("home.html", {
        "request": request,
        "trending": trending,
        "biggest_gaps": biggest_gaps,
        "recent_releases": recent_releases,
    })
```

### `routes/browse.py`

```python
# Supports: category, sort (recent|hype_gap|item_count|hype_score), hype_gap_min, page
# HTMX partial: if HX-Request header → return just #topic-list div contents
```

### API routes (`/api/...`)

```python
GET /api/topic/{slug}   → TopicResponse (JSON)
GET /api/topics         → list[TopicSummary] (JSON)
GET /api/sources        → list[SourceResponse] (JSON)
```

---

## Jinja2 filters (register in app.py)

```python
from datetime import datetime, timezone

def timeago(dt_str: str) -> str:
    """'3 days ago', '2 hours ago', etc."""
    ...

def dateformat(dt_str: str) -> str:
    """'12 May 2026'"""
    ...

def domain(url: str) -> str:
    """Extract domain for favicon: 'https://theverge.com/...' → 'theverge.com'"""
    from urllib.parse import urlparse
    return urlparse(url).netloc.lstrip("www.")

def truncate(s: str, length: int = 30) -> str:
    return s if len(s) <= length else s[:length - 1] + "…"

app.jinja_env.filters["timeago"] = timeago
app.jinja_env.filters["dateformat"] = dateformat
app.jinja_env.filters["domain"] = domain
app.jinja_env.filters["truncate"] = truncate
```

---

## Dependencies

```
fastapi>=0.111
uvicorn[standard]>=0.29
jinja2>=3.1
python-multipart>=0.0.9
aiofiles>=23.0
```

---

## Running locally

```bash
cd AiBriefing
uvicorn ground_ai_web.app:app --reload --port 8080
```

---

## Definition of done

- [ ] Topic page: coverage bar renders with correct proportions for each tier
- [ ] Hype gap badge visible inline with topic title, correct colour tier
- [ ] Tier rows: top 3 source pills visible without expanding; rows with ≤3 items open by default
- [ ] Source pills show favicons (or gracefully hide on error)
- [ ] Home page: 3 sections render with real data
- [ ] Browse: HTMX filter/sort updates list without full reload (verify in Network tab)
- [ ] Mobile (375px): coverage bar doesn't overflow; tier rows stack cleanly; gap badge readable
- [ ] `GET /health` returns 200 with non-zero `active_topics`
- [ ] No 500 on any route when DB is populated
- [ ] `prefers-reduced-motion`: bar animations don't fire (test in devtools)
