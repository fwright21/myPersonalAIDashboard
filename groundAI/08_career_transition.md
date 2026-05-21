# Phase 8 — Career Transition Intelligence

**Routing:** `product_design` + `recommendation_system` tag -> claude-sonnet-4-6 Medium
**Effort:** Medium-high — turns public AI evidence into personal next-step guidance
**Output:** local/private career transition layer using Ground AI claims + job/skills evidence

---

## Objective

Ground AI should not stop at "what is happening in AI?" The more useful second layer is:

> Given AI capability changes and the job market, how should someone with my current skills move toward a target role?

Example:

> I am a conversation designer. I want to become a software developer. AI is disrupting the old junior-dev path. What route is still credible, what should I learn, what portfolio proves it, and what should I avoid wasting time on?

This phase adds a private, owner-focused transition planner. Public Ground AI remains a claim/evidence product; the career layer consumes that evidence to generate pragmatic paths.

---

## Product Principle

Do not give generic career advice. Every recommendation should connect to:

- current user skills
- target role
- evidence from Ground AI claims/events
- labor-market/job-posting signals where available
- concrete portfolio proof
- uncertainty and assumptions

The product should say:

```text
Because AI is compressing some entry-level coding tasks, do not aim only at generic junior developer.
Aim at a hybrid role where your conversation-design background is an advantage:
AI application developer, conversational AI developer, AI UX engineer, product engineer, or automation developer.
```

---

## Scope

V1 is local/private. No public user accounts.

In scope:

- one local profile
- current skills inventory
- target role exploration
- role recommendations
- skill-gap map
- portfolio roadmap
- weekly transition plan
- evidence links back to Ground AI topics/claims

Out of scope:

- resume scraping
- automated job applications
- salary negotiation advice
- psychometric testing
- public profile pages
- guaranteeing employment outcomes

---

## Data Model

Additive migration: `migrations/004_career_transition.sql`.

### `career_profiles`

```sql
CREATE TABLE IF NOT EXISTS career_profiles (
    id INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    current_role TEXT,
    target_direction TEXT,
    location TEXT,
    constraints_json TEXT,                 -- time/week, budget, remote/on-site, visa, etc.
    skills_json TEXT,                      -- [{name, level, evidence}]
    preferences_json TEXT,                 -- industries, work style, risk tolerance
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### `career_roles`

Curated target roles, not scraped blindly.

```sql
CREATE TABLE IF NOT EXISTS career_roles (
    id INTEGER PRIMARY KEY,
    role_key TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    role_family TEXT,                      -- software, ai_product, data, design_engineering, automation
    ai_exposure TEXT,                      -- low|medium|high
    entry_path_difficulty TEXT,            -- low|medium|high
    recommended_for_json TEXT,             -- source backgrounds this role fits
    required_skills_json TEXT,
    proof_projects_json TEXT,
    risk_notes TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

Seed roles:

- `ai_application_developer`
- `conversational_ai_developer`
- `ai_ux_engineer`
- `product_engineer`
- `full_stack_developer_ai_tools`
- `automation_workflow_developer`
- `llm_evaluation_specialist`
- `software_qa_ai_tools`
- `technical_product_manager_ai`

### `career_impact_signals`

Connect Ground AI claims to jobs/skills.

```sql
CREATE TABLE IF NOT EXISTS career_impact_signals (
    id INTEGER PRIMARY KEY,
    topic_id INTEGER REFERENCES topics(id),
    claim_id INTEGER REFERENCES topic_claims(id),
    affected_role_key TEXT,
    affected_skill TEXT,
    impact_type TEXT NOT NULL
        CHECK (impact_type IN ('automates','augments','raises_bar','creates_demand','reduces_demand','unclear')),
    confidence REAL NOT NULL DEFAULT 0.0,
    summary TEXT,
    evidence_json TEXT,                    -- source item ids / urls
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_career_impact_role ON career_impact_signals(affected_role_key);
CREATE INDEX IF NOT EXISTS idx_career_impact_skill ON career_impact_signals(affected_skill);
```

### `transition_plans`

```sql
CREATE TABLE IF NOT EXISTS transition_plans (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES career_profiles(id),
    target_role_key TEXT NOT NULL,
    plan_title TEXT NOT NULL,
    rationale TEXT,
    confidence REAL NOT NULL DEFAULT 0.0,
    assumptions_json TEXT,
    risks_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### `transition_plan_steps`

```sql
CREATE TABLE IF NOT EXISTS transition_plan_steps (
    id INTEGER PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES transition_plans(id),
    phase_name TEXT NOT NULL,              -- foundation|build|proof|market
    sequence_num INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    skill_targets_json TEXT,
    deliverable TEXT,
    evidence_required TEXT,
    estimated_weeks INTEGER,
    status TEXT DEFAULT 'pending'
        CHECK (status IN ('pending','active','done','skipped')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## Career Recommendation Logic

Implement `ground_ai/career.py`.

```python
def recommend_target_roles(profile_id: int) -> list[dict]:
    """
    Rank career_roles for this profile using:
    - transferable skills
    - missing skills
    - AI disruption risk
    - job-market/labor signals
    - portfolio feasibility
    """
```

Scoring dimensions:

| Dimension | Meaning |
|---|---|
| transfer fit | current skills map to role requirements |
| buildability | can prove the role through portfolio in 8-16 weeks |
| AI leverage | AI tools make entry more feasible, not less |
| market resilience | role is less likely to be a pure commodity junior path |
| evidence confidence | recommendations backed by Ground AI/labor signals |

For a conversation designer -> software developer profile, the default ranking should likely be:

1. conversational AI developer
2. AI application developer
3. AI UX engineer
4. product engineer
5. full-stack developer for AI tools
6. generic junior software developer

Reason: the first five preserve domain leverage while adding implementation skill.

---

## Transition Plan Shape

A plan should have four phases:

### 1. Foundation

Goal: become technically literate enough to build/debug small apps.

Typical skills:

- Git/GitHub
- JavaScript/TypeScript basics
- Python basics
- HTTP/APIs
- SQL
- debugging

### 2. Build

Goal: build working software that uses AI in realistic workflows.

Typical skills:

- frontend app
- backend route/API
- database persistence
- auth if needed
- LLM API integration
- structured outputs/tool calls
- deployment

### 3. Proof

Goal: demonstrate judgment, not just tutorials.

Portfolio should show:

- problem framing
- product decisions
- code quality
- evals/testing
- failure handling
- metrics
- user workflow understanding

### 4. Market

Goal: target credible roles and package the transition.

Outputs:

- role-specific portfolio narrative
- resume bullets
- LinkedIn/GitHub positioning
- target company list
- interview prep gaps

---

## Suggested Portfolio Templates

Seed templates in `career_roles.proof_projects_json`:

### Conversation Designer -> AI Developer

1. **Support Agent With Evals**
   - LLM support assistant
   - conversation fallbacks
   - retrieval over docs
   - eval tests for hallucination/handoff quality

2. **Conversation Flow Compiler**
   - turns dialogue specs into a working web prototype
   - shows design-to-code leverage

3. **AI Feature Evidence Tracker**
   - mini Ground AI clone for one vertical
   - claim/evidence/source-class model

4. **Workflow Automation App**
   - real user workflow
   - database + API + deployment
   - AI assists but does not replace product logic

5. **LLM Evaluation Dashboard**
   - compares prompts/models
   - tracks pass/fail examples
   - explains product tradeoffs

---

## Evidence Sources

The career layer may use:

- Ground AI claim/evidence data
- official labor-market datasets where available
- manually curated reports
- job postings if a feed is later added
- user-provided target job descriptions

Each plan must separate:

- **Observed evidence**: linked source/claim/job data
- **Inference**: the system's reasoning from that evidence
- **Assumption**: user-specific assumption needing confirmation

---

## Webfront / Local UI

Add private routes under `/career`.

| Route | Purpose |
|---|---|
| `GET /career` | current profile + active plan |
| `GET /career/profile` | edit local profile |
| `POST /career/profile` | save local profile |
| `GET /career/roles` | ranked target roles |
| `GET /career/plan/{id}` | transition plan |
| `POST /career/plan/generate` | generate/refresh plan |

UI sections:

1. Current profile
2. Best target roles
3. Skill gap map
4. Portfolio proof projects
5. 12-week plan
6. Evidence/assumptions
7. Risks and "do not over-index on this"

This can remain local/private even if the public Ground AI site is deployed.

---

## Privacy

- Career profile is local-only by default.
- Do not include private profile data in public API endpoints.
- If deployed publicly, `/career` must be disabled unless auth is added.
- Keep career tables out of public JSON endpoints.

---

## Definition of Done

- [ ] Career tables exist
- [ ] Seed target roles are inserted idempotently
- [ ] One local profile can be stored
- [ ] Role recommendation function ranks target roles with rationale
- [ ] A transition plan can be generated from profile + target role
- [ ] Plan includes skill gaps, portfolio projects, weekly steps, risks, and assumptions
- [ ] Plan links to Ground AI claims/signals where relevant
- [ ] `/career` routes are local/private only
- [ ] The conversation-designer -> software-developer scenario produces a credible hybrid-role path

