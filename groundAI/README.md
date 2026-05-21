# Ground AI — Project Folder

Ground AI is built on top of AiBriefing. See main project context in `../PROJECT_CONTEXT.md`.

## Files in this folder

| File | Purpose |
|---|---|
| `MASTER_SPEC.md` | Comprehensive system spec — architecture, data model, non-goals, risks |
| `ROUTING_PLAN.md` | Per-phase model routing with effort levels (free-first per `routing_policy`) |
| `01_schema.md` | Phase 1 — schema migration spec (SQL DDL) |
| `02_source_ratings.md` | Phase 2 — source ratings curation (50 seed sources) |
| `03_topics.md` | Phase 3 — topic detection pipeline (clustering + LLM naming) |
| `04_aggregation.md` | Phase 4 — per-topic aggregation engine + hype-vs-reality |
| `05_webfront.md` | Phase 5 — FastAPI public webfront |
| `06_coverage_items.md` | Phase 6 — unified coverage corpus from raw sources + prediction sources |
| `07_claim_evidence.md` | Phase 7 — claim/event model, evidence taxonomy, "is it really good?" verdicts |
| `08_career_transition.md` | Phase 8 — private career-transition intelligence layer |
| `09_claim_first_product.md` | Phase 9 — claim-first product reset |
| `10_visual_redesign.md` | Phase 10 — light evidence-workbench visual redesign |
| `11_polish.md` | Phase 11 — search, browse filters, hype meter |
| `12_deploy.md` | Phase 12 — hosting + auto-update wiring |
| `13_career_path_briefs.md` | Phase 13 — CV upload + AI Career Path Briefs |
| `14_expert_role_predictions.md` | Phase 14 — Linkup-backed expert predictions for role-specific AI impact |
| `15_visual_goal_route.md` | Phase 15 — visual route from current role to final goal |
| `16_simplified_career_brief.md` | Phase 16 — simplified career brief reading order |

## Build order

Sequential. Each phase depends on the previous. Phase 2 (ratings curation) is human work and can run in parallel with Phase 3.

## Source of truth

The routing_policy in `~/.claude/models.json` (and the synced copy in `claude-workflow-optimizer/data/models.json`) drives model selection. Hook `~/.claude/hooks/creation_gate.py` injects it on every CREATION prompt.
