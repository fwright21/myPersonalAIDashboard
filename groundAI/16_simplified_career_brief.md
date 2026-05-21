# Phase 16 — Simplified Career Brief

**Output:** career briefs keep the useful visual route, but reduce repeated sections and move supporting detail behind expandable panels.

## Product Problem

The career brief was becoming more useful, but too dense:

- repeated route sections
- expert evidence taking too much page space
- job-market details and skill evidence competing with the main answer
- language that felt more like a report than a decision aid

## Product Change

Make the default reading path:

1. Verdict and short summary
2. Four-card quick read
3. Route to final goal
4. What AI changes
5. Expandable evidence/detail panels

## Rules

- Keep the main answer visible.
- Move source detail, job-market config, skill extraction, and optional side bets behind expanders.
- Remove duplicate route-in-stages sections.
- Use simpler labels:
  - “First step” instead of “nearest wedge” where possible
  - “Fit check” instead of “evidence balance”
  - “Job market” instead of “local job-market evidence”
- Keep missing evidence visible.

## Implementation Checklist

- [x] Add compact quick-read cards
- [x] Remove duplicate route section
- [x] Simplify route language
- [x] Collapse expert evidence
- [x] Collapse optional income/side-bet ideas
- [x] Collapse job-market detail
- [x] Collapse skill/evidence detail
