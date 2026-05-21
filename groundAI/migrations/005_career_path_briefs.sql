-- Ground AI: Phase 13 AI Career Path Briefs.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS career_path_briefs (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES career_profiles(id),
    target_title TEXT NOT NULL,
    target_role_key TEXT,
    source_filename TEXT,
    cv_text_preview TEXT,
    extracted_skills_json TEXT,
    transferable_skills_json TEXT,
    missing_skills_json TEXT,
    verdict TEXT NOT NULL,
    brief_json TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_career_path_briefs_profile ON career_path_briefs(profile_id);
CREATE INDEX IF NOT EXISTS idx_career_path_briefs_updated ON career_path_briefs(updated_at DESC);

INSERT OR IGNORE INTO schema_migrations (version) VALUES ('005_career_path_briefs');
