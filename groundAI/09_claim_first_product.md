# Phase 09 - Claim-First Product Reset

## Objective

Make Ground AI feel less like a random trend dashboard and more like a public AI evidence desk.

The first screen should answer:

> People are talking about X. Is it really any good? What evidence exists, which source classes are amplifying it, who is skeptical at the source-class level, and what evidence is still missing?

The product should evaluate claims, source classes, and evidence quality. It should not call out or rank individual people.

## Problem this fixes

The current UI still centers "topics", "trending", and "hype gaps". That makes weak clusters feel important even when the evidence is thin. Ground News works because the unit of attention is a news story plus a coverage map. Ground AI needs the equivalent: an AI claim/event plus an evidence map.

## Product principles

- Lead with claims, not generic topic names.
- Prefer fewer useful cards over many noisy clusters.
- Show why a claim is worth checking.
- Explain missing source classes explicitly.
- Separate "amplification" from "evidence".
- Keep individual people out of the product surface; use source classes and outlets.
- Connect AI claims to career impact when the claim affects work, skills, roles, hiring, or software delivery.

## Homepage

Replace the old sections:

- Trending now
- Biggest hype gaps
- Recent model releases

With:

- Claims worth checking
- Evidence gaps
- Career impact signals
- A direct search/check box for a claim or product name

Homepage cards must show:

- Canonical claim text
- Verdict status
- Evidence level
- Confidence
- Number of source items
- Missing coverage, if present
- Compact source-class coverage bar

## Browse

The browse route remains `/browse` for compatibility, but the user-facing label becomes "Claims".

Filters and sort should be claim oriented:

- Most recent
- Highest confidence
- Most evidence
- Most sources
- Biggest hype gap

## Topic Detail Page

The topic detail page becomes an evidence brief:

1. Claim verdict at the top
2. Evidence summary
3. Coverage map by source class
4. Missing source classes
5. What each source class is saying
6. Career impact, when present

## Search

Search must match canonical claims and verdict summaries, not only topic titles and descriptions.

## Data Contract

Use existing Phase 07 tables:

- `topic_claims`
- `topic_items.item_role`
- `topic_items.stance`
- `topic_items.evidence_strength`
- `topic_items.source_class`

No new migration is required for this phase.

## Acceptance Criteria

- Homepage no longer presents "trending topics" as the primary product.
- Claim cards use `topic_claims.claim_text` when available.
- Browse page is user-facing "Claims", not "All topics".
- Search checks title, description, entity, claim text, and verdict summary.
- Detail page reads as an evidence brief.
- Individual people are not named as reliability targets or ranked.
