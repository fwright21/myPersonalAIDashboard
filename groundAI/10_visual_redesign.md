# Phase 10 - Visual Redesign

## Objective

Replace the current dark, purple-heavy interface with a lighter evidence-workbench UI that feels more like a serious research product than a crypto-style trend tracker.

## Problem this fixes

The current theme is visually noisy, too dark, and too generic. It makes low-quality clusters feel dramatic. The product needs a calmer visual language that supports scanning, comparison, and repeated use.

## Visual Direction

Use a light editorial/workbench style:

- Page background: near-white slate
- Surfaces: white
- Borders: cool light gray
- Primary accent: clear blue
- Evidence positive: green
- Evidence warning: amber/orange
- Contradiction: red
- Neutral/missing: slate

Avoid:

- Purple-dominant palettes
- Dark navy/slate full-page backgrounds
- Gradient blobs or decorative orbs
- Oversized landing-page hero composition
- Cards inside cards
- Marketing copy in place of usable product controls

## Layout

- The app should open directly into the working product.
- Use a wider content area than the old 4xl layout.
- Keep cards compact and scannable.
- Prefer dense evidence rows, badges, bars, and tables over decorative panels.
- Use 6-8px corner radius.
- Text must not overflow controls on mobile.

## Component Requirements

### Navigation

- White background with a clear border.
- Product name remains "Ground AI".
- Primary nav labels: Claims, Sources, Career.
- Search input says "Check an AI claim...".

### Claim Card

Each card should show:

- Verdict badge
- Evidence level and confidence
- Claim text
- Optional entity/category metadata
- Missing source class, if any
- Source count and last updated time
- Compact source-class bar

### Evidence Brief Page

Use sections with simple borders and white surfaces. Claim verdict must be the strongest visual element, not the old hype score.

### Career Page

The career page should feel first-class, not like a side utility. It should make the user's transition path visible immediately:

- Current role and target direction
- Best target role
- Skill leverage
- Weekly plan
- Assumptions and risks

## Acceptance Criteria

- No full-page dark theme remains.
- Primary UI no longer uses purple as the dominant accent.
- All visible app templates use the new light workbench style.
- Claim/evidence status is clearer than hype-gap styling.
- `/`, `/browse`, `/topic/{slug}`, `/sources`, `/search`, `/about`, and `/career` render coherently on desktop and mobile widths.
