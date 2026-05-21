# Phase 7 — Claim & Evidence Intelligence

**Routing:** `product_logic` + `llm_classification` tag -> claude-sonnet-4-6 Medium
**Effort:** Medium-high — defines the core "is it really good?" layer
**Output:** claim/event model, evidence taxonomy, source-role classification, confidence/verdict summaries

---

## Objective

After Phase 6, Ground AI has enough coverage items to behave like a coverage product. This phase changes the product object from a generic "topic" to a concrete **AI claim/event**.

The page should answer:

> People are talking about X. Is it actually any good? Who is saying it, what evidence exists, who is skeptical, who is amplifying it, and which source class is missing?

This is the main product differentiator.

---

## Product Model

Keep the existing `topics` table for compatibility, but treat each active topic as one of:

| Type | Meaning |
|---|---|
| `event` | Something happened: launch, release, paper, policy update |
| `claim` | Someone asserts a capability, impact, benchmark, timeline, or labor implication |
| `debate` | Multiple source classes disagree on meaning/evidence |

The UI may still say "topic" in navigation, but internal logic should say **claim/event**.

---

## Evidence Taxonomy

Every coverage item attached to a claim/event gets a role:

| Role | Meaning |
|---|---|
| `primary_claim` | Original announcement, paper, vendor post, author claim |
| `independent_evidence` | Third-party evidence, reproducible test, implementation report |
| `benchmark` | Numeric eval, leaderboard, controlled test |
| `practitioner_report` | Hands-on user/dev experience |
| `skeptical_analysis` | Limitations, failed replication, critique |
| `amplification` | Social/creator/newsletter spread without much new evidence |
| `context` | Background explainer or neutral coverage |
| `policy_safety` | governance, safety, social impact analysis |
| `labor_impact` | job/skills/workflow implication |

Every item also gets a stance:

| Stance | Meaning |
|---|---|
| `supportive` | supports the claim |
| `skeptical` | challenges or limits the claim |
| `mixed` | contains both support and caveats |
| `neutral` | describes without taking a position |
| `unclear` | insufficient content to infer stance |

And evidence strength:

| Strength | Meaning |
|---|---|
| `none` | assertion or reaction only |
| `weak` | anecdote, demo, single example |
| `moderate` | hands-on report, partial benchmark, multiple consistent reports |
| `strong` | reproducible benchmark, primary data, independent replication |

---

## Data Model

Additive migration: `migrations/003_claim_evidence.sql`.

### `topic_claims`

One canonical claim/event per topic for v1.

```sql
CREATE TABLE IF NOT EXISTS topic_claims (
    id INTEGER PRIMARY KEY,
    topic_id INTEGER NOT NULL REFERENCES topics(id),
    claim_text TEXT NOT NULL,
    claim_type TEXT NOT NULL
        CHECK (claim_type IN (
            'capability','quality','benchmark','timeline',
            'adoption','economic','labor','safety','other'
        )),
    object_name TEXT,                         -- model/tool/company/feature
    actor TEXT,                               -- company/lab/source class, not person profile
    status TEXT NOT NULL DEFAULT 'unknown'
        CHECK (status IN (
            'supported','promising','early','overhyped',
            'contradicted','mixed','unknown'
        )),
    confidence REAL NOT NULL DEFAULT 0.0,      -- 0..1
    evidence_level TEXT NOT NULL DEFAULT 'none'
        CHECK (evidence_level IN ('none','weak','moderate','strong')),
    verdict_summary TEXT,
    missing_coverage_json TEXT,                -- list[str]
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(topic_id)
);

CREATE INDEX IF NOT EXISTS idx_topic_claims_topic ON topic_claims(topic_id);
CREATE INDEX IF NOT EXISTS idx_topic_claims_status ON topic_claims(status);
CREATE INDEX IF NOT EXISTS idx_topic_claims_claim_type ON topic_claims(claim_type);
```

### Extend `topic_items`

```sql
ALTER TABLE topic_items ADD COLUMN item_role TEXT;
ALTER TABLE topic_items ADD COLUMN stance TEXT;
ALTER TABLE topic_items ADD COLUMN evidence_strength TEXT;
ALTER TABLE topic_items ADD COLUMN source_class TEXT;
ALTER TABLE topic_items ADD COLUMN claim_relevance REAL DEFAULT 0.0;
```

Allowed values are enforced in application code for SQLite migration simplicity.

---

## LLM Prompts

Add to `ground_ai/prompts.py`.

### `CLAIM_EXTRACTION_PROMPT`

Input: topic title, description, 5-12 representative coverage items.

Output JSON:

```json
{
  "claim_text": "Concise neutral claim being evaluated",
  "claim_type": "capability|quality|benchmark|timeline|adoption|economic|labor|safety|other",
  "object_name": "Claude Code agents",
  "actor": "Anthropic / AI coding tool vendors / social coverage",
  "is_discrete": true
}
```

Rules:

- Return null if the items are broad category chatter rather than one claim/event.
- Do not name or score individuals.
- If a person is the source, convert to source class, e.g. "creator/social source".
- Phrase the claim neutrally, not as marketing.

### `EVIDENCE_CLASSIFICATION_PROMPT`

Input: claim, item title/summary/source tier.

Output JSON:

```json
{
  "item_role": "primary_claim|independent_evidence|benchmark|practitioner_report|skeptical_analysis|amplification|context|policy_safety|labor_impact",
  "stance": "supportive|skeptical|mixed|neutral|unclear",
  "evidence_strength": "none|weak|moderate|strong",
  "excerpt": "short evidence excerpt or title-derived summary"
}
```

---

## Scoring Logic

Implement `ground_ai/claims.py`.

```python
def refresh_claim_for_topic(topic_id: int) -> dict:
    """
    Extract/refresh canonical claim, classify attached items,
    compute evidence status/confidence, write topic_claims.
    """
```

Status heuristic:

| Condition | Status |
|---|---|
| strong benchmark or independent evidence + practitioner support | `supported` |
| moderate evidence + limited skepticism | `promising` |
| mostly primary/social claims, little independent evidence | `early` |
| high amplification + weak/no evidence + practitioner skepticism | `overhyped` |
| strong skeptical/contradictory evidence | `contradicted` |
| both strong support and strong skepticism | `mixed` |
| insufficient coverage | `unknown` |

Confidence inputs:

- distinct source count
- distinct source class count
- evidence strength distribution
- source tier diversity
- recency
- contradiction level

Do not show a high-confidence verdict with fewer than:

- 3 distinct source keys
- 2 distinct source classes
- at least one non-amplification item

---

## Missing Coverage Detection

The key Ground News-like feature is "what source class is absent?"

For each claim/event, detect missing coverage classes:

```python
REQUIRED_BY_CLAIM_TYPE = {
    "capability": ["primary_claim", "independent_evidence", "practitioner_report", "skeptical_analysis"],
    "benchmark": ["primary_claim", "benchmark", "independent_evidence", "skeptical_analysis"],
    "labor": ["primary_claim", "labor_impact", "practitioner_report", "policy_safety"],
    "safety": ["primary_claim", "policy_safety", "skeptical_analysis", "independent_evidence"],
}
```

Examples:

- "No independent benchmark coverage yet"
- "High social amplification, little practitioner evidence"
- "No labor-market evidence despite job-impact claim"
- "Only vendor/primary sources have covered this"

---

## Webfront Changes

Update topic page structure:

1. **Claim Header**
   - neutral claim text
   - status badge: supported/promising/early/overhyped/mixed/unknown
   - confidence

2. **Evidence So Far**
   - compact table: role, source class, stance, strength, item

3. **Coverage Map**
   - existing tier bar
   - add role distribution bar: primary/evidence/benchmark/practitioner/skeptic/amplification

4. **Amplification vs Evidence**
   - not "person X hyped this"
   - show source classes: social/creator/newsletter/press/community

5. **Missing Coverage**
   - visible above source list if important

6. **Future Impact Preview**
   - placeholder if Phase 8 not implemented yet

---

## No-Person-Callout Policy

Ground AI may link to a source item, but it must not create person-level scores or named criticism.

Allowed:

- "Creator/social coverage is high"
- "Newsletter coverage is mostly optimistic"
- "Practitioner communities are skeptical"
- "No independent benchmark coverage yet"

Not allowed:

- "Person X is a hype source"
- "Person X has a bad track record"
- ranking individual commentators
- per-person reliability pages

If a source item is authored by an individual, display it as a source link only.

---

## Integration Order

`briefing.py` post-ingestion after Phase 6:

```python
backfill_coverage_items(days=14)
detect_topics_from_recent_items(days=7)
refresh_aggregations(updated_only=True)
refresh_claims(updated_only=True)
```

---

## Definition of Done

- [ ] `topic_claims` table exists
- [ ] Each active topic can have one canonical claim/event
- [ ] Attached items are classified by role, stance, and evidence strength
- [ ] Topic page answers "is it really good?" with a cautious status
- [ ] Missing coverage is shown prominently
- [ ] Hype/overhyped status is suppressed when source diversity is too low
- [ ] No UI creates individual commentator profiles or scores
- [ ] At least 10 manually reviewed claims have plausible status/evidence classifications

