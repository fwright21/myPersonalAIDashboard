# Phase 14 — Expert Role Predictions

**Output:** career briefs explain how AI is likely to affect a target role using source-backed expert signals, not only static role templates.

## Product Problem

The career layer is useful as a starting point, but its current AI-impact advice feels generic because it mostly comes from local role profiles:

- risk level by role
- transferable/missing skills
- generic “AI raises the bar” advice
- local job tracker status

The next version needs to answer:

> What are credible expert sources predicting about this role or role family, and what does that mean for this specific transition?

## Principles

- Do not call out individual people as the product surface.
- Prefer organization-level sources: AI labs, academic centers, labor-market research, policy groups, workforce reports, credible technology analysis.
- Separate three things visibly:
  - expert/source evidence
  - Ground AI inference for the role
  - missing source classes
- Avoid pretending that broad AI productivity forecasts equal role-specific hiring evidence.
- If live evidence is unavailable, say so plainly.

## Evidence Provider

Use Linkup as the optional live web evidence provider.

Configuration:

```bash
LINKUP_API_KEY=...
```

Search endpoint:

- `POST https://api.linkup.so/v1/search`
- `Authorization: Bearer <token>`
- `outputType: searchResults`
- `depth: standard`

Use targeted queries for:

- target title
- matched role family
- adjacent role names
- automation vs augmentation
- skill demand
- junior hiring
- skeptical labor-market views

## UI Additions

Add an **Expert Role Forecast** section to each career brief.

It should show:

- status: sourced / not configured / no results / error
- role-specific forecasts with a timeframe
- source-backed evidence used for each forecast
- skeptical read
- missing source class

Example forecast shape:

```json
{
  "timeframe": "Now to 24 months",
  "role_effect": "Junior implementation gets less protected",
  "prediction": "AI coding tools raise the baseline for simple implementation. The valuable path is building reliable AI apps with data, APIs, tests, deployment, observability, and product judgment.",
  "why_it_matters": "Tutorial apps will not prove enough. The portfolio needs to show where AI-generated code failed and how you debugged it.",
  "evidence": [
    {
      "title": "source title",
      "url": "https://...",
      "source_class": "labor policy",
      "snippet": "short extracted source text"
    }
  ]
}
```

## Missing Evidence Handling

If `LINKUP_API_KEY` is missing:

- do not generate fake expert evidence
- show setup hint
- mark “Live expert-source search” as missing

If Linkup returns no results:

- keep role-specific internal forecast visible
- mark it as needing expert search
- show missing source classes

If results exist but no labor/policy source appears:

- flag “Labor-market or policy evidence” as missing

If results exist but no job tracker rows exist:

- keep the job-market section separate and mark it missing/not populated

## Implementation Checklist

- [x] Add Linkup search client using `LINKUP_API_KEY`
- [x] Add expert-source domain allowlist
- [x] Add role-family query expansion
- [x] Add source-class classification
- [x] Add role-specific AI-effect forecast templates
- [x] Attach matching source evidence to each forecast
- [x] Add expert forecast block to career brief UI
- [x] Preserve honest not-configured/no-result/error states
