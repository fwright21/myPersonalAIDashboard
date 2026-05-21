# Ground AI — Routing Plan

Corrected TASK ASSESSMENT with free-first routing per `routing_policy` in `~/.claude/models.json`.

```
TASK ASSESSMENT
───────────────
Complexity: complex

Model plan — SPEC WRITING (this document set):
  Phase 1 spec (SQL DDL — schema draft):     llama-3.3-70b via Groq — drafting tag (free-first)
  Phase 2 spec (source ratings schema):      llama-3.3-70b via Groq — drafting tag (free-first)
  Phase 3 spec (topic detection algorithm):  claude-sonnet-4-6 Medium — planning tag (paid-first)
  Phase 4 spec (aggregation computation):    claude-sonnet-4-6 Medium — planning tag (paid-first)
  Phase 5 spec (webfront system design):     claude-sonnet-4-6 Medium — system_design tag (paid-first)
  Phase 6 spec (coverage corpus):            claude-sonnet-4-6 Medium — data_pipeline tag (paid-first)
  Phase 7 spec (claim/evidence intelligence): claude-sonnet-4-6 Medium — product_logic tag (paid-first)
  Phase 8 spec (career transition):          claude-sonnet-4-6 Medium — product_design tag (paid-first)
  Phase 9 spec (claim-first product reset):  claude-sonnet-4-6 Medium — product_design tag (paid-first)
  Phase 10 spec (visual redesign):           claude-sonnet-4-6 + ui-ux-pro-max — system_design tag (paid-first)
  Phase 11 spec (search + polish features):  llama-3.3-70b via Groq — drafting tag (free-first)
  Phase 12 spec (deploy + infra):            claude-sonnet-4-6 Medium — system_design tag (paid-first)

Model plan — IMPLEMENTATION:
  Phase 1 (write SQL migration):             qwen/qwen2.5-coder-32b-instruct via NIM — code_writing (free-first), Low effort
  Phase 2 (curate 50 sources):               Human editorial — no model; meta/llama-3.1-8b-instruct (NIM) for extraction if needed
  Phase 3 (topics.py pipeline):              qwen/qwen2.5-coder-32b-instruct via NIM — code_writing, Medium effort
                                             Escalate to Codex GPT-5.3-Codex if clustering logic is non-trivial
  Phase 4 (aggregator.py):                   qwen/qwen2.5-coder-32b-instruct via NIM — code_writing, Medium effort
                                             Escalate to Codex GPT-5.2-Codex for computation design decisions
  Phase 5 (webfront FastAPI + templates):    claude-sonnet-4-6 + ui-ux-pro-max — system_design (paid-first), Medium effort
  Phase 6 (coverage_items backfill):         qwen/qwen2.5-coder-32b-instruct via NIM — code_writing, Medium effort
                                             Escalate to Codex GPT-5.3-Codex for migration/query compatibility
  Phase 7 (claims.py evidence layer):        Codex GPT-5.3-Codex — code_writing + classification logic, Medium-high effort
  Phase 8 (career.py transition layer):      Codex GPT-5.3-Codex — product logic + web routes, Medium-high effort
  Phase 9 (claim-first routes/templates):    Codex GPT-5.3-Codex — product UI + query updates, Medium effort
  Phase 10 (visual redesign):                Codex GPT-5.3-Codex — frontend implementation, Medium effort
  Phase 11 (search, filters, hype meter):    claude-haiku-4-5 — execution tag (locked spec), Low effort
  Phase 12 (Railway/Fly deploy + launchd):   mistralai/codestral-22b-instruct-v0.1 via NIM — dockerfile/ci_cd tag (free-first), Low effort
                                             Escalate to Haiku if config decisions required
  Audit (pipeline + classification quality): Codex GPT-5.4 + Model QA Specialist — verification, High effort

Verbosity:
  Phase 1: COMPACT
  Phase 2: COMPACT
  Phase 3: EXPAND (novel algorithm, decisions needed)
  Phase 4: EXPAND (computation design, formula choices)
  Phase 5: EXPAND (system design + UI decisions)
  Phase 6: EXPAND (schema/data compatibility)
  Phase 7: EXPAND (claim/evidence product logic)
  Phase 8: EXPAND (personal planning logic and privacy)
  Phase 9: EXPAND (product surface changes)
  Phase 10: EXPAND (visual system rewrite)
  Phase 11: COMPACT (executing locked spec)
  Phase 12: COMPACT
  Audit: EXPAND

Token strategy:
  Handoff between Phase 2 and Phase 3 (context reset before complex algorithm phases).
  Handoff between Phase 5 and Phase 6 (product pivot: webfront exists but data model must be corrected).
  Handoff between Phase 10 and Phase 11 (spec is locked by this point; switch to Haiku for execution).
  Phase 12 runs separately: open NIM context and use mistralai/codestral-22b-instruct-v0.1.

Compression:
  Phase 1: ultra-compressed-answers-codex | Scenario: code generation from locked DDL spec
  Phase 2: caveman | Scenario: editorial list, no reasoning needed
  Phase 3: compact-mode | Scenario: algorithm planning, needs readability
  Phase 4: compact-mode | Scenario: computation design, needs readability
  Phase 5: compact-mode | Scenario: system design + UI, needs full context
  Phase 6: compact-mode | Scenario: data migration and compatibility reasoning
  Phase 7: compact-mode | Scenario: claim/evidence classification and UI logic
  Phase 8: compact-mode | Scenario: private career planner and recommendation logic
  Phase 9: compact-mode | Scenario: claim-first product reset
  Phase 10: compact-mode | Scenario: visual redesign across templates
  Phase 11: ultra-compressed-answers-codex | Scenario: locked spec execution
  Phase 12: ultra-compressed-answers-codex | Scenario: config + wiring from locked spec
  Audit: compact-mode | Scenario: review output, needs explainability

Switch instructions:
  ⚠️ Phase 3: If in Sonnet session → proceed (paid-first tag). Otherwise open Claude Code.
  ⚠️ Phase 5: Ensure ui-ux-pro-max skill is active in Claude Code for template work.
  ⚠️ Phase 6: Treat as schema/data migration; verify against current DB counts before coding.
  ⚠️ Phase 8: Keep `/career` local/private unless auth is explicitly added.
  ⚠️ Phase 9: Replace topic/trend-first UI with claim/evidence-first UI.
  ⚠️ Phase 10: Replace the dark/purple-heavy UI with the light evidence workbench.
  ⚠️ Phase 11: After Phase 10 planner/product UI is locked → /model haiku (or switch to Haiku).
  ⚠️ Phase 12: Make handoff → open NIM context and route to mistralai/codestral-22b-instruct-v0.1.
  ⚠️ Audit: Make handoff → /codex:rescue with audit brief, or invoke Model QA Specialist subagent.
```

---

## Per-phase routing rationale

| Phase | Task type tag | Routing rationale |
|---|---|---|
| 1 — schema SQL | `code_writing` | Free-first. qwen/qwen2.5-coder-32b-instruct via NIM. Verified working. |
| 2 — source curation | `extraction` / human | Curation is human judgment. meta/llama-3.1-8b-instruct (NIM) for batch extraction subtasks. |
| 3 — topic detection | `planning` | Paid-first. HDBSCAN + LLM-naming pipeline has novel design decisions and failure modes to reason about. |
| 4 — aggregation engine | `planning` | Paid-first. Hype score formula requires reasoning about semantics, not just code generation. |
| 5 — webfront | `system_design` | Paid-first. Multiple moving parts: routing, templates, HTMX interaction design, API contract. |
| 6 — unified coverage items | `data_pipeline` | Paid-first for spec; implementation can start free-first but must preserve existing DB compatibility. |
| 7 — claim/evidence intelligence | `product_logic` | Paid-first. This is the core product judgment layer and needs cautious evidence semantics. |
| 8 — career transition intelligence | `recommendation_system` | Paid-first. Recommendations need privacy, assumptions, and evidence boundaries. |
| 9 — claim-first product reset | `product_design` | Paid-first. This is the core usefulness correction: claims and evidence replace generic topic trends. |
| 10 — visual redesign | `system_design` | Paid-first. The template system needs a coherent visual reset across all public routes. |
| 11 — polish + search | `execution` | Free-first / Haiku. Spec is fully locked by this point; it's just execution. |
| 12 — deploy | `dockerfile` / `ci_cd` | Free-first. mistralai/codestral-22b-instruct-v0.1 via NIM. Verified available. |
| Audit | `verification` | Escalate above executor. Executor was Sonnet; audit goes to GPT-5.4 or Model QA Specialist. |

---

## Escalation triggers

Escalate to next tier in chain when:
- Free model produces misaligned output after 1 correction pass
- Task genuinely requires context length > free model supports
- Design decisions emerge mid-implementation (treat as new planning sub-task → Sonnet)
- Two correction passes required on the same artifact

Do NOT escalate just because the task is "big" or "important". Escalate on evidence of failure.
