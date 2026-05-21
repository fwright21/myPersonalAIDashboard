-- Ground AI: Phase 8 private career transition intelligence.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS career_profiles (
    id INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    current_role TEXT,
    target_direction TEXT,
    location TEXT,
    constraints_json TEXT,
    skills_json TEXT,
    preferences_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS career_roles (
    id INTEGER PRIMARY KEY,
    role_key TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    role_family TEXT,
    ai_exposure TEXT,
    entry_path_difficulty TEXT,
    recommended_for_json TEXT,
    required_skills_json TEXT,
    proof_projects_json TEXT,
    risk_notes TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS career_impact_signals (
    id INTEGER PRIMARY KEY,
    topic_id INTEGER REFERENCES topics(id),
    claim_id INTEGER REFERENCES topic_claims(id),
    affected_role_key TEXT,
    affected_skill TEXT,
    impact_type TEXT NOT NULL
        CHECK (impact_type IN (
            'automates','augments','raises_bar',
            'creates_demand','reduces_demand','unclear'
        )),
    confidence REAL NOT NULL DEFAULT 0.0,
    summary TEXT,
    evidence_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_career_impact_role ON career_impact_signals(affected_role_key);
CREATE INDEX IF NOT EXISTS idx_career_impact_skill ON career_impact_signals(affected_skill);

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

CREATE TABLE IF NOT EXISTS transition_plan_steps (
    id INTEGER PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES transition_plans(id),
    phase_name TEXT NOT NULL,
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

CREATE INDEX IF NOT EXISTS idx_transition_steps_plan ON transition_plan_steps(plan_id);
CREATE INDEX IF NOT EXISTS idx_transition_plans_profile ON transition_plans(profile_id);

INSERT OR IGNORE INTO schema_migrations (version) VALUES ('004_career_transition');

