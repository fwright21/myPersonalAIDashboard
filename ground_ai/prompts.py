# Ground AI — LLM prompt templates (Phase 3).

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


CLAIM_EXTRACTION_PROMPT = """Extract the single concrete AI claim or event being evaluated.

Topic: {topic_title}
Description: {topic_description}

Coverage items:
{item_excerpts}

Return JSON only, or null if this is broad category chatter:
{{
  "claim_text": "Concise neutral claim being evaluated",
  "claim_type": "capability|quality|benchmark|timeline|adoption|economic|labor|safety|other",
  "object_name": "Model, tool, feature, company, or null",
  "actor": "Company/lab/source class, not an individual profile",
  "is_discrete": true
}}

Rules:
- Do not score or profile individual people.
- If a person is the source, convert to a source class such as creator/social source.
- Phrase the claim neutrally, not as marketing."""


EVIDENCE_CLASSIFICATION_PROMPT = """Classify this item as evidence for the claim.

Claim: {claim_text}
Item title: {item_title}
Item excerpt: {item_excerpt}
Source: {source_name} (Tier {tier})

Return JSON only:
{{
  "item_role": "primary_claim|independent_evidence|benchmark|practitioner_report|skeptical_analysis|amplification|context|policy_safety|labor_impact",
  "stance": "supportive|skeptical|mixed|neutral|unclear",
  "evidence_strength": "none|weak|moderate|strong",
  "excerpt": "short evidence excerpt or title-derived summary"
}}"""
