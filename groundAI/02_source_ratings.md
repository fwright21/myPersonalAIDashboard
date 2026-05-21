# Phase 2 — Source Ratings Curation

**Routing:** `drafting` tag → llama-3.3-70b (spec) | Human editorial (implementation)
**Effort:** Low for schema; 1 day human editorial for curation
**Output:** `ground_ai/data/source_ratings.json` with 50 seed sources

---

## Objective

Produce the hand-curated source ratings file: 50 sources across all 8 tiers, each with factuality rating and hype tendency. This is the editorial layer — the thing that makes Ground AI credible.

This phase runs in parallel with Phase 3 (topic detection pipeline).

---

## File path

```
AiBriefing/
└── ground_ai/
    └── data/
        └── source_ratings.json
```

---

## Schema

```json
{
  "schema_version": "1",
  "last_updated": "YYYY-MM-DD",
  "methodology_url": "/about",
  "sources": [
    {
      "name": "string (unique key, matches items.source_name)",
      "display_name": "string (shown in UI)",
      "url": "string (homepage or feed URL)",
      "tier": "integer 1–8",
      "factuality_rating": "high | medium | low | mixed",
      "hype_tendency": "none | low | medium | high",
      "independence_signals": {
        "ownership": "string",
        "conflicts": ["array of strings"],
        "sponsorships": ["array of strings"]
      },
      "description": "string (one sentence, shown in /sources page)",
      "ingested_by_aibriefing": "boolean (true if AiBriefing already ingests this)"
    }
  ]
}
```

---

## Tier definitions (editorial reference)

| Tier | Name | Criteria |
|---|---|---|
| 1 | Primary research | Published by the org doing the research. Arxiv, lab blogs, official releases. |
| 2 | Benchmarks | Numerical evaluation by independent parties. No narrative spin. |
| 3 | Quality journalism | Professional editorial team, corrections policy, bylines with track records. |
| 4 | Curator newsletters | Individual expert commentary; factuality varies per author. Rate conservatively. |
| 5 | Podcasts | Conversational format; tendency to hedge. Rate by host's track record. |
| 6 | Community signal | Aggregated practitioner sentiment. Not fact-checked but wisdom-of-crowds. |
| 7 | Influencer/social | High distribution, low verification. Rate entire class as high hype by default. |
| 8 | Policy/safety | Government bodies, safety institutes. High factuality, slow to publish. |

---

## Rating criteria

**Factuality rating:**

| Rating | Criteria |
|---|---|
| `high` | Peer-reviewed / independently verified / official org publication / strong corrections record |
| `medium` | Generally accurate but some errors; corrections happen slowly or not at all |
| `low` | Frequent errors, speculation presented as fact, no correction culture |
| `mixed` | Depends on topic or author; use for multi-contributor outlets |

**Hype tendency:**

| Rating | Criteria |
|---|---|
| `none` | Pure data/numbers, no narrative (benchmark tables, arXiv abstracts) |
| `low` | Measured, cautious language; downsides acknowledged |
| `medium` | Positive framing; limitations mentioned but understated |
| `high` | Capability claims exceed evidence; superlatives; "game-changer" language |

---

## Seed list: 50 sources

### Tier 1 — Primary research (8 sources)

| name | display_name | url | factuality | hype |
|---|---|---|---|---|
| `anthropic_blog` | Anthropic | https://anthropic.com/news | high | low |
| `openai_blog` | OpenAI | https://openai.com/blog | high | medium |
| `deepmind_blog` | Google DeepMind | https://deepmind.google/research/publications | high | low |
| `meta_ai_blog` | Meta AI | https://ai.meta.com/blog | high | low |
| `mistral_blog` | Mistral AI | https://mistral.ai/news | high | low |
| `arxiv_cs_ai` | arXiv CS.AI | https://arxiv.org/list/cs.AI/recent | high | none |
| `papers_with_code` | Papers With Code | https://paperswithcode.com | high | none |
| `huggingface_blog` | HuggingFace Blog | https://huggingface.co/blog | high | low |

### Tier 2 — Benchmarks (5 sources)

| name | display_name | url | factuality | hype |
|---|---|---|---|---|
| `lmsys_arena` | LMSYS Chatbot Arena | https://chat.lmsys.org | high | none |
| `hf_open_llm_leaderboard` | HF Open LLM Leaderboard | https://huggingface.co/spaces/HuggingFaceH4/open_llm_leaderboard | high | none |
| `artificial_analysis` | Artificial Analysis | https://artificialanalysis.ai | high | none |
| `vellum_evals` | Vellum LLM Leaderboard | https://www.vellum.ai/llm-leaderboard | high | none |
| `stanford_hai` | Stanford HAI | https://hai.stanford.edu | high | low |

### Tier 3 — Quality journalism (8 sources)

| name | display_name | url | factuality | hype |
|---|---|---|---|---|
| `mit_tech_review` | MIT Technology Review | https://www.technologyreview.com | high | low |
| `the_verge_ai` | The Verge (AI) | https://www.theverge.com/ai-artificial-intelligence | medium | medium |
| `wired_ai` | WIRED (AI) | https://www.wired.com/tag/artificial-intelligence | medium | medium |
| `ars_technica_ai` | Ars Technica (AI) | https://arstechnica.com/ai | high | low |
| `bloomberg_tech` | Bloomberg Technology | https://www.bloomberg.com/technology | medium | low |
| `financial_times_tech` | FT Technology | https://www.ft.com/technology | medium | low |
| `semafor_ai` | Semafor AI | https://www.semafor.com/topic/technology | medium | low |
| `reuters_tech` | Reuters Technology | https://www.reuters.com/technology | medium | low |

### Tier 4 — Curator newsletters (8 sources)

| name | display_name | url | factuality | hype |
|---|---|---|---|---|
| `import_ai` | Import AI (Jack Clark) | https://importai.substack.com | high | low |
| `the_batch` | The Batch (DeepLearning.AI) | https://www.deeplearning.ai/the-batch | high | low |
| `ai_snake_oil` | AI Snake Oil | https://www.aisnakeoil.com | high | low |
| `one_useful_thing` | One Useful Thing (Mollick) | https://www.oneusefulthing.org | high | medium |
| `latent_space` | Latent Space | https://www.latent.space | high | low |
| `stratechery` | Stratechery (Ben Thompson) | https://stratechery.com | high | medium |
| `pragmatic_engineer` | Pragmatic Engineer | https://newsletter.pragmaticengineer.com | high | low |
| `ai_tidbits` | AI Tidbits | https://www.aitidbits.ai | medium | medium |

### Tier 5 — Podcasts (5 sources)

| name | display_name | url | factuality | hype |
|---|---|---|---|---|
| `hard_fork` | Hard Fork (NYT) | https://www.nytimes.com/column/hard-fork | medium | medium |
| `lex_fridman` | Lex Fridman Podcast | https://lexfridman.com/podcast | medium | high |
| `no_priors` | No Priors | https://www.nopriorspod.com | medium | medium |
| `cognitive_revolution` | Cognitive Revolution | https://www.cognitiverevolution.ai | medium | medium |
| `ai_daily_brief` | AI Daily Brief | https://www.aidailybrief.com | medium | medium |

### Tier 6 — Community signal (7 sources)

| name | display_name | url | factuality | hype |
|---|---|---|---|---|
| `reddit_localllama` | r/LocalLLaMA | https://www.reddit.com/r/LocalLLaMA | medium | low |
| `reddit_machinelearning` | r/MachineLearning | https://www.reddit.com/r/MachineLearning | medium | low |
| `hacker_news` | Hacker News | https://news.ycombinator.com | medium | low |
| `github_issues_trending` | GitHub (trending AI repos) | https://github.com/trending | medium | low |
| `reddit_artificial` | r/artificial | https://www.reddit.com/r/artificial | low | medium |
| `reddit_singularity` | r/singularity | https://www.reddit.com/r/singularity | low | high |
| `lobsters` | Lobste.rs | https://lobste.rs | medium | low |

### Tier 7 — Influencer/social (4 sources)

| name | display_name | url | factuality | hype |
|---|---|---|---|---|
| `twitter_ai_influencers` | AI Twitter (aggregated >50k) | https://twitter.com | low | high |
| `youtube_ai_creators` | YouTube AI creators | https://www.youtube.com | low | high |
| `linkedin_ai_thought_leaders` | LinkedIn AI | https://www.linkedin.com | low | high |
| `substack_ai_hype` | AI hype Substacks | https://substack.com | mixed | high |

### Tier 8 — Policy/safety (5 sources)

| name | display_name | url | factuality | hype |
|---|---|---|---|---|
| `uk_ai_safety_institute` | UK AI Safety Institute | https://www.gov.uk/government/organisations/ai-safety-institute | high | low |
| `nist_ai` | NIST AI | https://www.nist.gov/artificial-intelligence | high | none |
| `eu_ai_office` | EU AI Office | https://digital-strategy.ec.europa.eu/en/policies/ai-office | high | none |
| `anthropic_safety` | Anthropic Safety Research | https://www.anthropic.com/research | high | low |
| `openai_safety` | OpenAI Safety | https://openai.com/safety | high | low |

---

## JSON template (first 3 entries, remaining follow same pattern)

```json
{
  "schema_version": "1",
  "last_updated": "2026-05-08",
  "methodology_url": "/about",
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
      "description": "Primary research and product announcements from Anthropic.",
      "ingested_by_aibriefing": true
    },
    {
      "name": "arxiv_cs_ai",
      "display_name": "arXiv CS.AI",
      "url": "https://arxiv.org/list/cs.AI/recent",
      "tier": 1,
      "factuality_rating": "high",
      "hype_tendency": "none",
      "independence_signals": {
        "ownership": "Cornell University",
        "conflicts": [],
        "sponsorships": []
      },
      "description": "Preprint server for AI research papers. Unreviewed but primary source.",
      "ingested_by_aibriefing": false
    },
    {
      "name": "hacker_news",
      "display_name": "Hacker News",
      "url": "https://news.ycombinator.com",
      "tier": 6,
      "factuality_rating": "medium",
      "hype_tendency": "low",
      "independence_signals": {
        "ownership": "Y Combinator",
        "conflicts": ["vc_portfolio_bias"],
        "sponsorships": []
      },
      "description": "Tech practitioner community. Low hype; strong skepticism. Discussion-heavy.",
      "ingested_by_aibriefing": true
    }
  ]
}
```

---

## Curation process

1. Copy the seed list above into `ground_ai/data/source_ratings.json`.
2. For each source, verify:
   - The `name` key matches exactly what AiBriefing stores in `items.source_name` (or add to ingest if new).
   - Factuality and hype ratings reflect recent 12 months of output, not historical reputation.
3. Cross-check independence signals: google "[source] ownership", "[source] investor".
4. Any sources where the rating is uncertain → mark `factuality_rating: "mixed"`, note in description.
5. After populating JSON, run `ground_ai/tiers.py` loader to verify it parses cleanly.

---

## Loader: `ground_ai/tiers.py` (interface contract)

The phase 3 pipeline imports:

```python
from ground_ai.tiers import get_source_tier, SOURCE_RATINGS

def get_source_tier(source_name: str) -> dict | None:
    """Return full rating dict for source_name, or None if unknown."""

def auto_classify_unknown_source(source_name: str, sample_items: list[dict]) -> dict:
    """LLM-suggest tier for source not in JSON. Returns suggestion + flags for_human_review=True."""
```

Unknown sources (not in JSON) get auto-classified by Groq with `for_human_review: True` flag — they display in UI as "Unrated source" until manually reviewed.
