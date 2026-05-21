# Ground AI — Implementation Spec

**Status:** Draft v1
**Owner:** Francesca
**Built on:** AiBriefing infrastructure
**Target ship:** ~6 weeks part-time

---

## 1. Mission

A public-facing AI hype-check and evidence website. For any AI claim/event — model release, feature, paper, benchmark, labor-impact claim, or announcement — aggregate what each source class is saying and answer:

> People are talking about X. Is it actually any good? Who is saying it, what evidence exists, who is skeptical, who is amplifying it, and which source class is missing?

Source-tier rating is the editorial layer. The product evaluates claims and source classes, not individual commentators. Not a startup, not commercial — a useful public utility.

Second layer: a local/private career-transition planner that uses Ground AI evidence to answer "given my current skills and AI/job-market disruption, how do I move toward a target role?"

**Tagline:** "What's actually being said about [AI thing], and what should you do about it?"

---

## 2. Why this can ship in ~6 weeks

70% already exists in AiBriefing:

| Already built | Files |
|---|---|
| Source ingestion (HN, Reddit, YouTube, podcasts) | `briefing.py` |
| Database + embeddings (SQLite + Chroma) | `database.py`, `embeddings.py` |
| LLM analysis (Groq llama-3.3-70b) | throughout |
| Trend tracking (topic velocity) | `trends.py` |
| HTML dashboard | `dashboard.py`, `insights_dashboard.py` |
| Action tracking | `telegram_bot.py`, `chat.py` |

We add:

| Need | New file/module |
|---|---|
| Source tier metadata + ratings | `ground_ai/tiers.py`, `ground_ai/data/source_ratings.json` |
| Topic-centric data model | DB migration + `ground_ai/topics.py` |
| Per-topic aggregation | `ground_ai/aggregator.py` |
| Hype-vs-reality calculation | `ground_ai/aggregator.py` |
| Public webfront | `ground_ai_web/` (FastAPI + Jinja2) |
| Unified coverage corpus | `ground_ai/coverage.py`, `coverage_items` |
| Claim/evidence intelligence | `ground_ai/claims.py`, `topic_claims` |
| Private career transition layer | `ground_ai/career.py`, `/career` local routes |

---

## 3. Non-goals (v1)

Explicitly **not** building in v1:

- Individual commentator profiles (legal risk; deferred indefinitely)
- Track records per person (tier-level only)
- User accounts / auth (read-only public site)
- Public personalisation per visitor (career layer is local/private only)
- Mobile app (mobile-responsive web is sufficient)
- Real-time updates (5-minute refresh max; most updates daily)
- Comments / social features
- Aged-prediction outcome tracking with full automation (manual review for v1)
- Individual influencer callouts, rankings, or reliability pages
- Career advice without evidence/assumption labels

---

## 4. Architecture

```
        ┌────────────────────────────────────────┐
        │  EXISTING AiBriefing ingestion         │
        │  HN · Reddit · YouTube · Podcasts · RSS│
        └────────────────────┬───────────────────┘
                             │
                             ▼
                ┌────────────────────────┐
                │  raw_sources +         │
                │  prediction_sources    │
                └────────────┬───────────┘
                             │
                             ▼
                ┌────────────────────────┐
                │  coverage_items [NEW]  │
                │  + embedding (Chroma)  │
                └────────────┬───────────┘
                             │
                             ▼
        ┌────────────────────────────────────────┐
        │  GROUND AI — TOPIC/CLAIM DETECTION     │
        │  ground_ai/topics.py                   │
        │  • cluster recent items                │
        │  • LLM names claim/event               │
        │  • classifies: claim/evidence/stance   │
        └────────────────────┬───────────────────┘
                             │
                             ▼
        ┌────────────────────────────────────────┐
        │  topics + topic_claims + topic_items   │
        └────────────────────┬───────────────────┘
                             │
                             ▼
        ┌────────────────────────────────────────┐
        │  GROUND AI — AGGREGATION  [NEW]        │
        │  ground_ai/aggregator.py               │
        │  • per-topic tier breakdown            │
        │  • hype-vs-reality computation         │
        │  • blindspot detection                 │
        └────────────────────┬───────────────────┘
                             │
                             ▼
        ┌────────────────────────────────────────┐
        │  CAREER TRANSITION LAYER [PRIVATE]     │
        │  ground_ai/career.py                   │
        │  • role/skill impact signals           │
        │  • portfolio path + weekly plan        │
        └────────────────────┬───────────────────┘
                             │
                             ▼
        ┌────────────────────────────────────────┐
        │  WEBFRONT  [NEW]                       │
        │  ground_ai_web/ (FastAPI + Jinja2)     │
        └────────────────────────────────────────┘
```

---

## 5. Data model

### 5.1 Existing tables to extend

**`sources` table** — add columns:

| Column | Type | Description |
|---|---|---|
| `tier` | INT | 1–8, see §6 |
| `factuality_rating` | TEXT | `high` / `medium` / `low` / `mixed` |
| `hype_tendency` | TEXT | `low` / `medium` / `high` |
| `independence_signals` | TEXT (JSON) | conflicts, ownership, sponsors |
| `display_name` | TEXT | for UI |
| `website_url` | TEXT | source's homepage |
| `description` | TEXT | one-liner shown in transparency page |

If `sources` table doesn't exist as a normalised table yet, derive from `items.source_name` and create one.

### 5.2 New tables

**`coverage_items`**

Normalized item layer across `raw_sources`, `prediction_sources`, and future sources. This fixes the current mismatch where Ground AI only sees a tiny prediction-source feed.

```sql
CREATE TABLE coverage_items (
    id INTEGER PRIMARY KEY,
    origin_table TEXT NOT NULL,             -- raw_sources|prediction_sources|saved_posts|manual
    origin_id INTEGER NOT NULL,
    source_key TEXT NOT NULL,               -- normalized key in source_ratings.json
    source_type TEXT,                       -- hn|reddit|youtube|blog|arxiv|newsletter|vendor|benchmark
    title TEXT NOT NULL,
    summary TEXT,
    url TEXT,
    published_at TIMESTAMP,
    ingested_at TIMESTAMP NOT NULL,
    score REAL,
    raw_metadata TEXT,                      -- JSON
    content_hash TEXT NOT NULL,
    status TEXT DEFAULT 'active',
    UNIQUE(origin_table, origin_id)
);
```

**`topics`**

```sql
CREATE TABLE topics (
    id INTEGER PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,            -- e.g. "gemma-4b"
    title TEXT NOT NULL,                  -- e.g. "Gemma 4b Release"
    category TEXT NOT NULL,               -- model_release|tool|paper|claim|announcement|benchmark
    entity TEXT,                          -- e.g. "Google DeepMind"
    description TEXT,                     -- LLM-generated summary
    first_detected_at TIMESTAMP NOT NULL,
    last_updated_at TIMESTAMP NOT NULL,
    item_count INT DEFAULT 0,
    hype_score REAL,                      -- computed
    practitioner_score REAL,              -- computed
    hype_gap REAL,                        -- computed
    status TEXT DEFAULT 'active',         -- active|archived|merged
    merged_into_topic_id INT REFERENCES topics(id)
);
CREATE INDEX idx_topics_slug ON topics(slug);
CREATE INDEX idx_topics_last_updated ON topics(last_updated_at DESC);
```

**`topic_items`** (association)

```sql
CREATE TABLE topic_items (
    topic_id INTEGER REFERENCES topics(id),
    coverage_item_id INTEGER REFERENCES coverage_items(id),
    relevance_score REAL,                 -- 0..1, from embedding similarity
    classification TEXT,                  -- claim|review|benchmark|discussion|hype|skeptical|neutral
    sentiment TEXT,                       -- positive|negative|mixed|neutral
    item_role TEXT,                       -- primary_claim|benchmark|practitioner_report|skeptical_analysis|...
    stance TEXT,                          -- supportive|skeptical|mixed|neutral|unclear
    evidence_strength TEXT,               -- none|weak|moderate|strong
    excerpt TEXT,                         -- LLM-extracted relevant passage
    classified_at TIMESTAMP NOT NULL,
    PRIMARY KEY (topic_id, coverage_item_id)
);
CREATE INDEX idx_topic_items_topic ON topic_items(topic_id);
CREATE INDEX idx_topic_items_item ON topic_items(coverage_item_id);
```

**`topic_claims`**

One canonical claim/event per topic for v1.

```sql
CREATE TABLE topic_claims (
    id INTEGER PRIMARY KEY,
    topic_id INTEGER REFERENCES topics(id),
    claim_text TEXT NOT NULL,
    claim_type TEXT,                       -- capability|quality|benchmark|timeline|adoption|economic|labor|safety
    object_name TEXT,
    actor TEXT,                            -- company/lab/source class, not person profile
    status TEXT DEFAULT 'unknown',         -- supported|promising|early|overhyped|contradicted|mixed|unknown
    confidence REAL DEFAULT 0.0,
    evidence_level TEXT DEFAULT 'none',
    verdict_summary TEXT,
    missing_coverage_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(topic_id)
);
```

**`predictions`** (lightweight v1)

```sql
CREATE TABLE predictions (
    id INTEGER PRIMARY KEY,
    topic_id INTEGER REFERENCES topics(id),
    coverage_item_id INTEGER REFERENCES coverage_items(id),
    text TEXT NOT NULL,                   -- the prediction itself
    claim_type TEXT,                      -- capability|timeline|impact|displacement
    verifiability TEXT,                   -- verifiable|partially|unverifiable
    made_at TIMESTAMP NOT NULL,
    outcome TEXT DEFAULT 'pending',       -- pending|borne_out|contradicted|unclear
    verified_at TIMESTAMP,
    verification_notes TEXT
);
```

### 5.3 Migration

Migrations are additive only, no destructive changes to existing AiBriefing data.

| Migration | Purpose |
|---|---|
| `001_ground_ai.sql` | original topics/topic_items/predictions/source tables |
| `002_coverage_items.sql` | normalized coverage corpus + source aliases |
| `003_claim_evidence.sql` | claim/event table + item role/stance/evidence fields |
| `004_career_transition.sql` | private career profile, roles, plans, impact signals |

---

## 6. Source tier system

Eight tiers, rated independently on factuality (track record) and hype tendency (pattern of overstating).

| Tier | Name | Examples | Default factuality | Default hype |
|---|---|---|---|---|
| 1 | Primary research | Anthropic blog, OpenAI blog, DeepMind, Meta AI, arXiv, Papers with Code, Stanford HAI, MIT CSAIL | high | low |
| 2 | Benchmarks | LMSYS Arena, HF Open LLM Leaderboard, ArtificialAnalysis, Vellum evals, Papers with Code | high | none |
| 3 | Quality journalism | MIT Tech Review, Verge, Wired, Ars Technica, Semafor, Bloomberg | medium-high | low-medium |
| 4 | Curator newsletters | Stratechery, Import AI, The Batch, AI Snake Oil, One Useful Thing, Latent Space, Pragmatic Engineer | varies per author | low-medium |
| 5 | Podcasts | Hard Fork, Lex Fridman, No Priors, Cognitive Revolution, AI Daily Brief | medium | medium |
| 6 | Community signal | r/LocalLLaMA, r/MachineLearning, HackerNews threads, GitHub issues, Discord aggregates | medium | low |
| 7 | Influencer/social | AI Twitter (>50k followers), YouTube creators, LinkedIn thought leaders | low-medium | high |
| 8 | Policy/safety | UK/US AI Safety Institute, NIST, EU AI Act updates, Anthropic/OpenAI safety publications | high | low |

**Editorial principle:** rate the *outlet*, not the individual. (Ground News pattern.)

**Storage:** `ground_ai/data/source_ratings.json`, hand-curated. Schema:

```json
{
  "sources": [
    {
      "name": "anthropic_blog",
      "display_name": "Anthropic",
      "url": "https://anthropic.com/news",
      "tier": 1,
      "factuality_rating": "high",
      "hype_tendency": "low",
      "independence_signals": {
        "ownership": "Anthropic PBC",
        "conflicts": ["sells_competing_models"],
        "sponsorships": []
      },
      "description": "Primary research and product announcements from Anthropic."
    }
  ]
}
```

Seed list: 50 sources covering all 8 tiers (curate during Phase 2).

---

## 7. Pipeline (new module: `ground_ai/`)

### 7.0 `ground_ai/coverage.py` — unified coverage corpus

Before topic detection, backfill all current ingestion outputs into `coverage_items`.

```python
def backfill_coverage_items(days: int | None = None) -> dict:
    """
    Idempotently normalize raw_sources + prediction_sources into coverage_items.
    """
```

This is required before Ground AI can behave like Ground News. HN/Reddit/blog/arXiv/YouTube items must flow into claim/event pages, not only `prediction_sources`.

### 7.1 `ground_ai/topics.py` — topic detection

**Trigger:** runs after each `briefing.py` ingestion cycle (hourly via existing launchd plist).

**Algorithm:**

1. Fetch coverage items from last 7 days not already assigned to a topic.
2. Cluster by embedding similarity:
   - Use existing Chroma embeddings.
   - HDBSCAN clustering (min_cluster_size=3, metric=cosine).
   - Each cluster = candidate topic.
3. For each candidate cluster:
   - Sample 5 representative items.
   - LLM call (Groq llama-3.3-70b): "Are these about a single discrete AI topic? If yes, return JSON: `{title, slug, category, entity, description}`. Otherwise return `null`."
4. Match against existing topics:
   - Embedding similarity > 0.85 → merge into existing topic.
   - Otherwise → create new topic.
5. Insert into `topic_items` with relevance scores.

**Pseudo-code:**

```python
def detect_topics_from_recent_items(days=7):
    items = get_unassigned_items(days)
    clusters = hdbscan_cluster(items, min_size=3)
    for cluster in clusters:
        topic_meta = llm_name_cluster(cluster)
        if topic_meta is None:
            continue
        existing = find_existing_topic(topic_meta, threshold=0.85)
        topic_id = existing.id if existing else create_topic(topic_meta)
        for item in cluster:
            classification = llm_classify_item_for_topic(item, topic_meta)
            insert_topic_item(topic_id, item.id, classification)
```

**LLM prompts** (in `ground_ai/prompts.py`):

- `TOPIC_NAMING_PROMPT` — given cluster excerpts, output structured topic metadata or null.
- `ITEM_CLASSIFICATION_PROMPT` — given item + topic, classify (claim/review/benchmark/etc.) and sentiment.

### 7.2 `ground_ai/tiers.py` — tier metadata

```python
def get_source_tier(source_name: str) -> dict:
    """Return tier, factuality, hype_tendency, etc. for a source."""

def auto_classify_unknown_source(source_name: str, sample_items: list) -> dict:
    """LLM-suggested tier for sources not in source_ratings.json. Flag for human review."""
```

### 7.3 `ground_ai/aggregator.py` — per-topic aggregation

For each topic, compute:

```python
def aggregate_topic(topic_id: int) -> dict:
    items = get_topic_items_with_source_tier(topic_id)

    by_tier = group_by_tier(items)

    hype_score = compute_hype_score(items)
    # = volume_in_tier_7 × normalised_positive_sentiment_skew

    practitioner_score = compute_practitioner_score(items)
    # = sentiment_avg in tier 6, weighted by recency

    benchmark_score = compute_benchmark_score(items)
    # = avg of any numerical benchmark mentions in tier 2

    hype_gap = hype_score - practitioner_score

    blindspots = detect_blindspots(by_tier)
    # tiers with very low coverage relative to others

    return {
        "topic_id": topic_id,
        "by_tier": by_tier,
        "hype_score": hype_score,
        "practitioner_score": practitioner_score,
        "benchmark_score": benchmark_score,
        "hype_gap": hype_gap,
        "blindspots": blindspots,
    }
```

Cache aggregations in topic row, refresh on new items.

### 7.4 `ground_ai/claims.py` — claim/evidence intelligence

For each topic, extract a canonical claim/event and classify attached items by evidence role.

```python
def refresh_claim_for_topic(topic_id: int) -> dict:
    """
    Extract/refresh canonical claim, classify attached items by role/stance/evidence,
    compute status/confidence, and write topic_claims.
    """
```

Status values:

- `supported`
- `promising`
- `early`
- `overhyped`
- `contradicted`
- `mixed`
- `unknown`

Core UI question:

> Is it really any good, or is coverage mostly amplification without evidence?

### 7.5 `ground_ai/predictions.py` — prediction extraction (light v1)

Extract specific verifiable predictions from items:

```python
def extract_predictions_from_item(item) -> list[dict]:
    """LLM extracts: 'X will Y by Z' style statements with concrete claims."""
```

Store in `predictions` table. Verification is manual for v1 (admin reviews monthly).

### 7.6 `ground_ai/career.py` — career transition intelligence

Private/local layer that converts Ground AI signals into role and learning-path recommendations.

```python
def recommend_target_roles(profile_id: int) -> list[dict]:
    """Rank target roles using transferable skills, market evidence, AI disruption risk, and portfolio feasibility."""

def generate_transition_plan(profile_id: int, target_role_key: str) -> dict:
    """Return skill gaps, proof projects, weekly plan, risks, and evidence links."""
```

Example v1 path:

> conversation designer -> conversational AI developer / AI application developer / product engineer, rather than generic junior developer first.

---

## 8. Public webfront (`ground_ai_web/`)

### 8.1 Stack

- **FastAPI** — async, type-safe, generates OpenAPI for free
- **Jinja2** — server-rendered HTML
- **Tailwind CSS** — styling
- **HTMX** — interactivity without SPA
- **uvicorn** — ASGI server
- Reads from same SQLite DB as AiBriefing (`aibriefing.db`)

### 8.2 Routes

| Route | Purpose |
|---|---|
| `GET /` | Homepage - claims worth checking, evidence gaps, career impact signals |
| `GET /topic/{slug}` | Evidence brief - verdict, coverage map, source-class detail, career impact |
| `GET /browse` | Browse - filter/sort claims |
| `GET /sources` | Transparency — every source, its tier and ratings |
| `GET /search?q=` | Topic search (uses embeddings) |
| `GET /about` | Methodology, source tier system explained |
| `GET /api/topic/{slug}` | JSON endpoint (future apps) |
| `GET /api/topics` | JSON list |
| `GET /career` | Local/private career transition planner (disabled on public deploy unless auth exists) |

### 8.3 Topic page layout

```
┌────────────────────────────────────────────┐
│  CLAIM: Gemma 4B is a strong local model   │
│  Status: promising · Evidence: moderate    │
├────────────────────────────────────────────┤
│  HYPE ████████░░  █  REALITY ████░░░░░░    │
│  GAP: SIGNIFICANT (visualised)             │
├────────────────────────────────────────────┤
│  EVIDENCE SO FAR                           │
│  primary · benchmark · practitioner · skeptic│
├────────────────────────────────────────────┤
│  WHAT EACH SOURCE CLASS IS SAYING          │
│                                            │
│  🟦 Primary (4)        ▼ expand            │
│  🟩 Benchmarks (3)     ▼                   │
│  🟨 Journalism (8)     ▼                   │
│  🟪 Newsletters (12)   ▼                   │
│  🟧 Practitioners (47) ▼                   │
│  🟥 Hype (134)         ▼                   │
│  🟫 Skeptics (5)       ▼                   │
├────────────────────────────────────────────┤
│  BLINDSPOT                                 │
│  Hype layer dominated by social coverage;  │
│  practitioners flag VRAM issues uncovered  │
│  by mainstream sources.                    │
├────────────────────────────────────────────┤
│  FUTURE IMPACT                             │
│  If this holds, local inference skills and │
│  evaluation literacy become more valuable. │
├────────────────────────────────────────────┤
│  AGED PREDICTIONS                          │
│  3 predictions made pre-release...         │
└────────────────────────────────────────────┘
```

### 8.4 File structure

```
ground_ai_web/
├── app.py                          # FastAPI entry
├── routes/
│   ├── __init__.py
│   ├── home.py
│   ├── topic.py
│   ├── browse.py
│   ├── sources.py
│   ├── search.py
│   └── api.py
├── templates/
│   ├── base.html                   # Tailwind shell
│   ├── home.html
│   ├── topic.html
│   ├── browse.html
│   ├── sources.html
│   ├── search.html
│   ├── about.html
│   └── components/
│       ├── coverage_bar.html
│       ├── tier_row.html
│       ├── blindspot.html
│       ├── hype_gap_badge.html
│       ├── source_pill.html
│       ├── topic_card.html
│       └── nav.html
└── static/
    ├── css/
    │   └── tailwind.css
    └── js/
        └── htmx.min.js
```

---

## 9. Phasing & owner

| Phase | Owner | Effort | Output |
|---|---|---|---|
| **0. Spec** | Sonnet 4.6 | 1 day | This document |
| **1. Schema migration** | Codex GPT-5.1-Codex-Mini | 0.5 day | `migrations/001_ground_ai.sql`, applied to `aibriefing.db` |
| **2. Source ratings curation** | Editorial (human) | 1 day | `ground_ai/data/source_ratings.json` with 50 seed sources |
| **3. Topic detection pipeline** | Sonnet 4.6 | 5–7 days | `ground_ai/topics.py`, `ground_ai/prompts.py`, integrated into `briefing.py` |
| **4. Aggregation engine** | Codex GPT-5.3-Codex | 2–3 days | `ground_ai/aggregator.py` with caching |
| **5. Webfront MVP** | Sonnet 4.6 + ui-ux-pro-max | 5–7 days | `ground_ai_web/` running locally |
| **6. Unified coverage items** | Sonnet 4.6 | 2–3 days | `coverage_items` backfill from `raw_sources` + `prediction_sources` |
| **7. Claim/evidence intelligence** | Sonnet 4.6 | 3–5 days | `ground_ai/claims.py`, `topic_claims`, item role/stance/evidence classification |
| **8. Career transition intelligence** | Sonnet 4.6 | 3–5 days | local/private `/career` planner, roles, skill gaps, portfolio path |
| **9. Claim-first product reset** | Codex GPT-5.3-Codex | 1–2 days | homepage, browse, search, and topic detail center claim/evidence utility |
| **10. Visual redesign** | Codex GPT-5.3-Codex | 1–2 days | light evidence-workbench UI across public and career routes |
| **11. Polish + search** | Haiku 4.5 | 2 days | semantic search, browse filters, hype meter polish |
| **12. Deploy + auto-update** | Sonnet 4.6 | 1–2 days | Hosted (Railway/Fly), launchd job updates topics post-ingestion |
| **Audit** | GPT-5.4 + Model QA Specialist | 1 day | Pipeline accuracy + classification quality review |

**Total: ~6 weeks part-time.**

---

## 10. Quality / evaluation

### 10.1 Topic detection quality

- **Manual eval set:** 100 known AI topics (model releases from past 12 months) as ground truth.
- **Metric:** precision (no junk topics) and recall (don't miss real topics).
- **Target:** precision > 0.9, recall > 0.8.

### 10.2 Source classification quality

- **Manual eval set:** 200 items labelled by hand for tier classification (claim/review/benchmark/etc.).
- **Target agreement:** > 85% with human label.

### 10.3 Aggregation correctness

- Spot check 20 topics monthly: does the hype gap reflect reality?
- Solicit feedback via a simple "this aggregation is off" button on topic page.

### 10.4 Hallucination guardrails

- Topic descriptions: must cite source items (link in UI).
- LLM never invents predictions or claims; only extracts from existing items.
- Aggregation scores derived from item classifications, not free-form LLM output.
- Claim verdicts must separate observed evidence, inference, and assumptions.
- Career recommendations must link to skill/role evidence or explicitly label assumptions.

### 10.5 Career transition quality

- Manual eval scenario: "conversation designer -> software developer in an AI-disrupted market."
- Target: recommendations should prefer credible hybrid roles before generic junior developer where transferable skills are strong.
- Each plan must include: skill gaps, portfolio proof, weekly steps, risks, assumptions, and evidence links.
- `/career` remains private/local unless auth is added.

---

## 11. Operational

### 11.1 Schedule

Existing AiBriefing schedule (launchd plists):
- `com.aibriefing.morning.plist` runs `briefing.py` hourly.

Add to `briefing.py` after item ingestion:
```python
from ground_ai.coverage import backfill_coverage_items
from ground_ai.topics import detect_topics_from_recent_items
from ground_ai.aggregator import refresh_aggregations
from ground_ai.claims import refresh_claims
from ground_ai.career import refresh_career_impact_signals

backfill_coverage_items(days=14)
detect_topics_from_recent_items(days=7)
refresh_aggregations(updated_only=True)
refresh_claims(updated_only=True)
refresh_career_impact_signals(updated_only=True)
```

### 11.2 Hosting

V1: deploy on Railway or Fly.io (free tier viable).
- DB: same `aibriefing.db` mounted as a volume, read-only for webfront.
- App ingest stays on local machine; webfront on cloud.

Alternative: keep webfront also local on Francesca's machine, expose via Cloudflare Tunnel.

### 11.3 Costs

- Groq API: already paying, marginal increase
- Embeddings: already done in AiBriefing, reused
- Hosting: $0–10/month
- Domain: ~$15/year

---

## 12. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Topic detection over-clusters or under-clusters | Tunable HDBSCAN params; manual override to merge/split topics |
| LLM classification drifts | Eval set re-run monthly; prompts versioned in `ground_ai/prompts.py` |
| Source ratings biased by editor | Publish methodology + sources transparently; allow public feedback |
| Particle pivots to AI-specific | Differentiate hard on source-tier rating + hype gap (their thing is multi-perspective, not source-trust) |
| Legal: profiling individuals | Source-tier rating only; never per-person tracking. Documented. |
| Career layer over-prescribes | Label assumptions, show evidence, keep plans editable and local/private. |
| AI moves too fast for weekly cadence | Auto-detection means new topics surface within an hour of ingestion |
| Site gets popular and DB load grows | SQLite scales fine for read-heavy public site at hobby scale; migrate to Postgres if needed |

---

## 13. Future (post-v1)

- Aged-prediction outcome tracking (semi-automated)
- Browser extension showing tier badges on Twitter/X posts
- Newsletter digest version
- Per-vertical Ground AI ("Ground AI Coding" — only dev-tool topics; "Ground AI Health" — only medical AI)
- Public feedback button on aggregations
- API for other tools to consume
- Optional: job-posting ingestion for career layer

---

## 14. Open questions

1. Source ratings methodology — fully editorial or partly community-graded?
2. Hosting — local with tunnel vs cloud? (cost vs reliability)
3. Domain name (groundai.x is likely taken; alternatives: aiground.io, hypecheck.ai, calibrated.ai)
4. Public launch timing — soft launch on HN / r/MachineLearning, or quiet build first?

---

## 15. Definition of done (v1)

- [ ] `topics` and `topic_items` tables exist in `aibriefing.db`
- [ ] `coverage_items` exists and includes recent HN/Reddit/YouTube/blog/arXiv/prediction items
- [ ] At least 50 sources rated in `source_ratings.json`
- [ ] Topic detection runs hourly and produces sensible clusters
- [ ] Active topics have canonical claim/event rows where possible
- [ ] Topic page shows claim status, evidence, skepticism, amplification, and missing coverage
- [ ] At least 20 active topics with full aggregation visible on local webfront
- [ ] All 8 tiers have at least one source actively ingesting
- [ ] Topic page renders all tier breakdowns + hype gap visual
- [ ] Local/private career layer can generate a credible transition plan from conversation designer to AI/software role
- [ ] Public site is deployed and reachable on a real domain
- [ ] About page documents methodology
- [ ] Sources page shows full tier list transparently

---

**End of spec v1.**
