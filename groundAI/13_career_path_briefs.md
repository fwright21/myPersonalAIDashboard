# Phase 13 - AI Career Path Briefs

## Objective

Recenter the product around personal, evidence-backed career transition briefs.

The user flow:

1. Upload a CV or paste profile text.
2. Choose or type a target job title.
3. Generate an AI Career Path Brief.
4. Show the route, risks, proof projects, skill gaps, and evidence balance.

The Ground News-style source system remains, but it becomes the evidence layer behind career recommendations rather than the primary product surface.

## Product Positioning

Not:

> Random AI claims dashboard.

Instead:

> I am X. I want to become Y. How has AI changed that route, what proof do I need, and what evidence supports the recommendation?

## Core Screen

The `/career` page should become the product entry point:

- Upload CV
- Paste CV/profile text fallback
- Current role field
- Target job title field
- Suggested target roles
- Generate brief button

## Brief Output

Each brief should include:

- Verdict: strong wedge / viable but hard / risky / unclear
- Current role and target role
- AI risk: current-role exposure, target-role exposure, and risk direction
- How to stay ahead of the wave
- Non-linear opportunity map: projects, public proof, freelance/productized services, portfolio assets
- Multiple income stream options with feasibility and risk labels
- Transferable skills
- Missing skills
- AI route shift: old path vs now vs near future
- Timeline stages
- Proof projects
- Role future: opportunities and risks
- Evidence balance:
  - labor-market evidence
  - AI disruption evidence
  - practitioner evidence
  - learning feasibility
- Missing evidence
- Source inputs used

## CV Handling

V1 is local-only and privacy-first:

- Do not upload CVs to external APIs by default.
- Extract plain text from `.txt`, `.md`, and `.pdf`.
- If parsing fails, use pasted text.
- Store only the derived profile and the generated brief in SQLite.
- Keep raw CV text out of public routes.

## Data Model

Add:

- `career_path_briefs`

Fields:

- `profile_id`
- `target_title`
- `target_role_key`
- `source_filename`
- `cv_text_preview`
- `extracted_skills_json`
- `transferable_skills_json`
- `missing_skills_json`
- `verdict`
- `brief_json`
- `created_at`
- `updated_at`

## Acceptance Criteria

- `/career` has a CV/profile upload form and target title input.
- User can generate a brief without deleting the existing source pages.
- Brief page explains the recommendation in concrete terms.
- Brief includes an evidence balance and missing evidence section.
- Brief includes an AI risk and opportunity section in plain English.
- Brief includes concrete "stay ahead" moves and possible income-stream experiments.
- The old career impact cards are not presented as the main product.
- Existing `/sources`, `/browse`, and topic evidence pages still work.
