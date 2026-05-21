"""Private career transition intelligence for Ground AI."""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "aibriefing.db"
JOB_PIPELINE_ROOT = Path.home() / "Documents" / "job-pipeline"
JOB_PIPELINE_APPLICATIONS = JOB_PIPELINE_ROOT / "log" / "applications.xlsx"
JOB_PIPELINE_PREFERENCES = JOB_PIPELINE_ROOT / "data_folder" / "work_preferences.yaml"
LINKUP_SEARCH_URL = "https://api.linkup.so/v1/search"


EXPERT_SOURCE_DOMAINS = [
    "hai.stanford.edu",
    "aiindex.stanford.edu",
    "stanford.edu",
    "oecd.org",
    "weforum.org",
    "mckinsey.com",
    "microsoft.com",
    "worklab.microsoft.com",
    "anthropic.com",
    "openai.com",
    "nber.org",
    "brookings.edu",
    "technologyreview.com",
    "hbr.org",
    "mit.edu",
]


EXPERT_DOMAIN_CLASSES = {
    "hai.stanford.edu": "academic AI research",
    "aiindex.stanford.edu": "academic AI research",
    "stanford.edu": "academic AI research",
    "mit.edu": "academic AI research",
    "nber.org": "labor economics",
    "oecd.org": "labor policy",
    "brookings.edu": "policy analysis",
    "weforum.org": "workforce forecast",
    "mckinsey.com": "management research",
    "microsoft.com": "workplace research",
    "worklab.microsoft.com": "workplace research",
    "anthropic.com": "AI lab evidence",
    "openai.com": "AI lab evidence",
    "technologyreview.com": "technology analysis",
    "hbr.org": "management analysis",
}


ROLE_AI_EFFECT_FORECASTS = {
    "conversational_ai_developer": [
        {
            "timeframe": "Now to 18 months",
            "role_effect": "Prompt-only work gets compressed",
            "prediction": "The weak version of this path is prompt/script writing. The stronger version becomes production conversation systems: tool use, retrieval, state, fallback, handoff, monitoring, and evals.",
            "why_it_matters": "A conversation designer has useful domain judgment, but the hiring signal needs to show that judgment inside working software.",
            "keywords": ["agent", "workflow", "retrieval", "evaluation", "automation", "assistant"],
        },
        {
            "timeframe": "12 to 36 months",
            "role_effect": "Quality and trust become the durable wedge",
            "prediction": "As vendors make basic chatbot setup easier, durable demand shifts toward people who can diagnose failure modes, design repair paths, and prove assistant quality with evals.",
            "why_it_matters": "Your edge is not that you can write better chatbot copy. It is that you can define what a good AI conversation should do under ambiguity and failure.",
            "keywords": ["trust", "quality", "risk", "evaluation", "customer", "governance"],
        },
    ],
    "ai_application_developer": [
        {
            "timeframe": "Now to 24 months",
            "role_effect": "Junior implementation gets less protected",
            "prediction": "AI coding tools raise the baseline for simple implementation. The valuable path is building reliable AI apps with data, APIs, tests, deployment, observability, and product judgment.",
            "why_it_matters": "Tutorial apps will not prove enough. The portfolio needs to show where AI-generated code failed, how you debugged it, and how the product behaves in edge cases.",
            "keywords": ["developer", "coding", "productivity", "software", "engineering", "automation"],
        },
        {
            "timeframe": "12 to 36 months",
            "role_effect": "Domain-specific apps beat generic wrappers",
            "prediction": "The market is likely to punish generic AI wrappers and reward apps that solve specific workflows with measurable reliability and clear human review boundaries.",
            "why_it_matters": "A transitioner can compete by using a domain wedge, not by trying to look like a generic junior developer.",
            "keywords": ["workflow", "agent", "enterprise", "adoption", "reliability", "work"],
        },
    ],
    "ai_ux_engineer": [
        {
            "timeframe": "Now to 18 months",
            "role_effect": "Low-fidelity design/prototype work gets cheaper",
            "prediction": "AI tools make first-draft UI, copy, and prototype generation faster. The durable AI UX role shifts toward interaction quality, eval criteria, stateful flows, instrumentation, and failure handling.",
            "why_it_matters": "The role is not protected by taste alone. It is protected by turning taste into measurable product behavior.",
            "keywords": ["design", "prototype", "productivity", "workflow", "user", "quality"],
        },
        {
            "timeframe": "12 to 36 months",
            "role_effect": "AI UX becomes a hybrid builder role",
            "prediction": "Teams are likely to value designers who can prototype with real model behavior, inspect failures, and collaborate technically with engineers on evals and telemetry.",
            "why_it_matters": "This makes React, APIs, analytics, and evals more important than a conventional design-only transition plan.",
            "keywords": ["skills", "augmentation", "engineering", "evaluation", "product", "workforce"],
        },
    ],
    "product_engineer": [
        {
            "timeframe": "Now to 24 months",
            "role_effect": "AI-assisted shipping becomes expected",
            "prediction": "The product engineer path becomes less about writing every line manually and more about deciding what to build, using AI safely, reviewing output, debugging, testing, and shipping coherent workflows.",
            "why_it_matters": "The transition plan should prove judgment and delivery, not just framework familiarity.",
            "keywords": ["developer", "productivity", "software", "skills", "work", "automation"],
        },
    ],
    "full_stack_developer_ai_tools": [
        {
            "timeframe": "Now to 24 months",
            "role_effect": "Full-stack basics are table stakes",
            "prediction": "AI lowers the cost of scaffolding, but full-stack AI tools still need data modeling, auth-like flows, human review, error handling, evals, and deployment discipline.",
            "why_it_matters": "The path is viable only if projects look production-shaped, not demo-shaped.",
            "keywords": ["software", "developer", "agent", "workflow", "deployment", "risk"],
        },
    ],
    "automation_workflow_developer": [
        {
            "timeframe": "Now to 18 months",
            "role_effect": "Near-term demand grows, but low-code-only work has a ceiling",
            "prediction": "AI adoption creates demand for workflow automation, but the durable version owns integrations, exceptions, data quality, human review, and monitoring.",
            "why_it_matters": "This can be a fast entry wedge, but it should lead toward code and systems ownership.",
            "keywords": ["automation", "workflow", "adoption", "productivity", "enterprise", "skills"],
        },
    ],
    "llm_evaluation_specialist": [
        {
            "timeframe": "Now to 36 months",
            "role_effect": "Evals become a bottleneck skill",
            "prediction": "As more AI features ship, evaluation, regression testing, and monitoring become core product work rather than a niche research activity.",
            "why_it_matters": "Conversation design can transfer strongly here if paired with Python, datasets, rubrics, and statistical thinking.",
            "keywords": ["evaluation", "benchmark", "reliability", "risk", "model", "agent"],
        },
    ],
    "software_qa_ai_tools": [
        {
            "timeframe": "Now to 24 months",
            "role_effect": "Rote QA is exposed, AI behavior testing grows",
            "prediction": "Manual repetitive testing gets more automatable, while testing non-deterministic AI systems, regressions, safety boundaries, and edge cases becomes more valuable.",
            "why_it_matters": "QA is strongest as a bridge if it develops into eval engineering and developer ownership.",
            "keywords": ["testing", "evaluation", "risk", "quality", "software", "automation"],
        },
    ],
    "technical_product_manager_ai": [
        {
            "timeframe": "Now to 24 months",
            "role_effect": "Generic PM writing is exposed; technical AI product judgment is stronger",
            "prediction": "AI can draft PRDs and research summaries, but teams need PMs who can define evals, risk boundaries, model behavior requirements, and technical tradeoffs.",
            "why_it_matters": "A transition plan should include prototypes and eval specs, not just product documents.",
            "keywords": ["product", "skills", "governance", "risk", "enterprise", "evaluation"],
        },
    ],
}


ROLE_IMPACT_VISUALS = {
    "conversational_ai_developer": {
        "bottom_line": "The role is not disappearing; the low-value slice moves from writing prompts and flows to proving that AI conversations work under messy real conditions.",
        "wedge": "Conversation design + APIs + evals + recovery paths",
        "decision": "Do not sell yourself as a prompt writer. Sell yourself as the person who can make AI assistants usable, testable, and recoverable.",
        "old_route": "Portfolio flows and chatbot scripts",
        "ai_route": "Working assistant systems with state, tool use, evals, and handoff logs",
        "route_points": {
            "old": "36,54 154,58 272,68 390,78",
            "ai": "36,82 154,62 272,38 390,24",
        },
        "task_impacts": [
            {"task": "Prompt/script drafting", "automation": 82, "future_demand": 34, "direction": "shrinking", "signal": "Vendor tools and model quality make first drafts cheaper."},
            {"task": "Conversation repair and escalation", "automation": 38, "future_demand": 78, "direction": "growing", "signal": "Ambiguous user behavior still needs design judgment."},
            {"task": "Assistant evals and QA", "automation": 28, "future_demand": 86, "direction": "growing", "signal": "Teams need proof that assistants behave reliably."},
            {"task": "Workflow integration", "automation": 44, "future_demand": 74, "direction": "growing", "signal": "AI assistants need data, tools, permissions, and human review."},
        ],
    },
    "ai_application_developer": {
        "bottom_line": "AI compresses simple implementation, so the useful path is not generic coding practice. It is reliable AI product work with data, tests, evals, deployment, and debugging.",
        "wedge": "Domain workflow knowledge + software fundamentals + LLM reliability",
        "decision": "Build fewer projects, but make them production-shaped: persistence, errors, tests, evals, and a real workflow reason.",
        "old_route": "Tutorial apps and junior tickets",
        "ai_route": "Reliable workflow apps with AI behavior, tests, and measurable failure handling",
        "route_points": {
            "old": "36,48 154,56 272,70 390,82",
            "ai": "36,84 154,60 272,36 390,22",
        },
        "task_impacts": [
            {"task": "Boilerplate and CRUD screens", "automation": 78, "future_demand": 42, "direction": "shrinking", "signal": "AI tools generate common patterns quickly."},
            {"task": "Debugging AI-generated code", "automation": 35, "future_demand": 82, "direction": "growing", "signal": "Teams still need people who understand why generated code breaks."},
            {"task": "Evals and reliability", "automation": 24, "future_demand": 88, "direction": "growing", "signal": "AI products need regression checks, not just demos."},
            {"task": "Domain workflow design", "automation": 32, "future_demand": 76, "direction": "growing", "signal": "Specific workflow knowledge is harder to copy than wrappers."},
        ],
    },
    "ai_ux_engineer": {
        "bottom_line": "AI makes first-draft UX cheaper. The durable AI UX path is owning model behavior in the interface: state, failures, eval criteria, analytics, and working prototypes.",
        "wedge": "Conversation design + interaction systems + prototype engineering + evals",
        "decision": "Do not position as design-only. Position as someone who can turn AI interaction judgment into running product experiments.",
        "old_route": "Case studies, mockups, and prototype polish",
        "ai_route": "Working AI prototypes with failure states, metrics, prompt variants, and eval dashboards",
        "route_points": {
            "old": "36,42 154,54 272,68 390,80",
            "ai": "36,84 154,58 272,34 390,20",
        },
        "task_impacts": [
            {"task": "First-draft UI/copy/prototypes", "automation": 84, "future_demand": 36, "direction": "shrinking", "signal": "AI tools can generate rough interface and content options quickly."},
            {"task": "AI interaction failure design", "automation": 34, "future_demand": 84, "direction": "growing", "signal": "Unclear intent, wrong answers, and recovery paths still need product judgment."},
            {"task": "Prompt/UI variant testing", "automation": 42, "future_demand": 76, "direction": "growing", "signal": "Teams need to compare model behavior, not just screens."},
            {"task": "Telemetry and eval criteria", "automation": 26, "future_demand": 82, "direction": "growing", "signal": "AI UX quality needs measurement: failure rate, handoff, trust, and task completion."},
        ],
    },
    "automation_workflow_developer": {
        "bottom_line": "AI increases demand for automation, but the fragile version is low-code task assembly. The durable version owns integrations, exceptions, data quality, and monitoring.",
        "wedge": "Process mapping + APIs + human review loops + monitoring",
        "decision": "Use automation as an entry wedge, but keep moving toward code and system ownership.",
        "old_route": "Low-code workflow builder",
        "ai_route": "AI workflow operator with integrations, exception handling, and review loops",
        "route_points": {
            "old": "36,44 154,54 272,68 390,78",
            "ai": "36,80 154,56 272,36 390,24",
        },
        "task_impacts": [
            {"task": "Simple task automation", "automation": 76, "future_demand": 48, "direction": "shrinking", "signal": "No-code and AI agents can cover simple handoffs."},
            {"task": "Exception handling", "automation": 36, "future_demand": 80, "direction": "growing", "signal": "Real workflows break in edge cases and need human review."},
            {"task": "API/data integration", "automation": 44, "future_demand": 78, "direction": "growing", "signal": "Useful automations need reliable data movement."},
            {"task": "Monitoring and quality checks", "automation": 30, "future_demand": 74, "direction": "growing", "signal": "AI steps need observability and rollback paths."},
        ],
    },
    "llm_evaluation_specialist": {
        "bottom_line": "This is one of the clearer AI-created paths: more AI features create more need for evals, regression tests, rubrics, and failure analysis.",
        "wedge": "Conversation quality judgment + Python + datasets + eval dashboards",
        "decision": "This is a strong bridge if you make the work technical enough: datasets, scripts, metrics, and repeatable test harnesses.",
        "old_route": "QA checklists and manual review",
        "ai_route": "Evaluation systems for model behavior, regressions, and product quality",
        "route_points": {
            "old": "36,48 154,58 272,70 390,78",
            "ai": "36,76 154,48 272,28 390,18",
        },
        "task_impacts": [
            {"task": "Manual spot checks", "automation": 66, "future_demand": 44, "direction": "shrinking", "signal": "Basic review can be partly automated or sampled."},
            {"task": "Rubric and dataset design", "automation": 30, "future_demand": 84, "direction": "growing", "signal": "Teams need criteria that reflect real user risk."},
            {"task": "Regression eval harnesses", "automation": 26, "future_demand": 88, "direction": "growing", "signal": "Model and prompt changes need repeatable checks."},
            {"task": "Failure analysis", "automation": 34, "future_demand": 80, "direction": "growing", "signal": "Someone must explain why AI failed and what to change."},
        ],
    },
}


GENERIC_IMPACT_VISUAL = {
    "bottom_line": "AI compresses routine production work and raises the value of judgment, systems ownership, domain expertise, and proof that work survives real use.",
    "wedge": "Domain edge + technical proof + measurable outcomes",
    "decision": "Avoid generic positioning. Show the specific workflow you can own and the evidence that it works.",
    "old_route": "Linear training and broad applications",
    "ai_route": "Visible proof, workflow ownership, and AI-assisted delivery",
    "route_points": {
        "old": "36,48 154,58 272,70 390,82",
        "ai": "36,78 154,58 272,38 390,24",
    },
    "task_impacts": [
        {"task": "Routine first drafts", "automation": 78, "future_demand": 38, "direction": "shrinking", "signal": "AI makes generic output cheaper."},
        {"task": "Quality judgment", "automation": 34, "future_demand": 78, "direction": "growing", "signal": "Outputs still need review, standards, and context."},
        {"task": "System ownership", "automation": 30, "future_demand": 82, "direction": "growing", "signal": "Organizations need people who own workflows, not just tasks."},
        {"task": "Domain translation", "automation": 38, "future_demand": 74, "direction": "growing", "signal": "Specific context remains a hiring wedge."},
    ],
}


SKILL_KEYWORDS = {
    "conversation design": ["conversation design", "dialogue design", "conversation designer", "voice design"],
    "ux writing": ["ux writing", "content design", "microcopy", "content strategy"],
    "prompt design": ["prompt design", "prompt engineering", "prompting", "llm prompts"],
    "user research": ["user research", "interviews", "usability", "research"],
    "stakeholder discovery": ["stakeholder", "discovery", "requirements", "workshops"],
    "product thinking": ["product thinking", "product strategy", "roadmap", "prioritization"],
    "python": ["python", "django", "fastapi", "flask", "pandas"],
    "typescript": ["typescript", "javascript", "node", "next.js", "react"],
    "react": ["react", "frontend", "ui components"],
    "apis": ["api", "apis", "rest", "graphql", "webhook", "integration"],
    "sql": ["sql", "sqlite", "postgres", "database", "databases"],
    "testing": ["testing", "tests", "pytest", "unit test", "qa"],
    "deployment": ["deployment", "deploy", "docker", "vercel", "railway", "aws"],
    "llm apis": ["openai", "anthropic", "claude", "gemini", "llm", "large language model"],
    "evals": ["eval", "evaluation", "rubric", "quality assurance", "benchmark"],
    "analytics": ["analytics", "metrics", "dashboard", "tracking"],
    "workflow tools": ["zapier", "make.com", "automation", "workflow"],
    "technical writing": ["technical writing", "documentation", "docs", "readme"],
}


ROLE_SEEDS = [
    {
        "role_key": "conversational_ai_developer",
        "title": "Conversational AI Developer",
        "description": "Builds production assistants, dialogue workflows, fallback logic, evals, and integrations.",
        "role_family": "ai_product",
        "ai_exposure": "high",
        "entry_path_difficulty": "medium",
        "recommended_for": ["conversation design", "ux writing", "prompt design", "support workflows"],
        "required_skills": ["python", "typescript", "apis", "llm apis", "evals", "sql", "conversation design"],
        "proof_projects": [
            "Support agent with retrieval, fallback rules, and hallucination evals",
            "Conversation flow compiler that turns dialogue specs into a working prototype",
            "LLM evaluation dashboard for conversation quality and handoff behavior",
        ],
        "risk_notes": "Avoid being only a prompt writer; prove you can build, test, and ship the workflow.",
    },
    {
        "role_key": "ai_application_developer",
        "title": "AI Application Developer",
        "description": "Builds useful software around LLM APIs, data, workflows, and product constraints.",
        "role_family": "software",
        "ai_exposure": "high",
        "entry_path_difficulty": "medium",
        "recommended_for": ["product thinking", "workflow design", "prompt design", "automation"],
        "required_skills": ["python", "typescript", "react", "apis", "sql", "llm apis", "deployment", "testing"],
        "proof_projects": [
            "AI workflow automation app with database persistence",
            "Claim/evidence tracker for one AI vertical",
            "Small full-stack app using structured LLM outputs and eval tests",
        ],
        "risk_notes": "The bar is higher than tutorials; portfolio needs shipped behavior and tests.",
    },
    {
        "role_key": "ai_ux_engineer",
        "title": "AI UX Engineer",
        "description": "Bridges UX, conversation design, prototyping, and implementation for AI product interfaces.",
        "role_family": "design_engineering",
        "ai_exposure": "high",
        "entry_path_difficulty": "medium",
        "recommended_for": ["ux design", "conversation design", "prototyping", "research"],
        "required_skills": ["typescript", "react", "ux systems", "llm apis", "evals", "analytics"],
        "proof_projects": [
            "AI product prototype with stateful flows and measurable failure states",
            "Prompt and UI variant testing dashboard",
            "Assistant UX teardown with rebuilt working prototype",
        ],
        "risk_notes": "Needs enough engineering depth to avoid being boxed into design-only work.",
    },
    {
        "role_key": "product_engineer",
        "title": "Product Engineer",
        "description": "Ships user-facing features end-to-end with product judgment and pragmatic engineering.",
        "role_family": "software",
        "ai_exposure": "medium",
        "entry_path_difficulty": "medium",
        "recommended_for": ["product thinking", "ux writing", "user research", "prototyping"],
        "required_skills": ["typescript", "react", "backend basics", "sql", "testing", "deployment"],
        "proof_projects": [
            "Deployed SaaS-style tool with auth-like flows and database state",
            "Feature analytics dashboard",
            "User workflow app with documented product decisions",
        ],
        "risk_notes": "Generic junior product engineering is competitive; AI/domain wedge helps.",
    },
    {
        "role_key": "full_stack_developer_ai_tools",
        "title": "Full-Stack Developer for AI Tools",
        "description": "Builds web apps that wrap AI capabilities in reliable user workflows.",
        "role_family": "software",
        "ai_exposure": "high",
        "entry_path_difficulty": "high",
        "recommended_for": ["workflow design", "systems thinking", "automation"],
        "required_skills": ["typescript", "react", "python", "apis", "sql", "auth", "deployment", "testing"],
        "proof_projects": [
            "Full-stack AI assistant with persistent projects and eval runs",
            "Admin dashboard for reviewing AI outputs",
            "Production-style app with error handling and deployment",
        ],
        "risk_notes": "Strongest path if you can show end-to-end implementation, not just AI demos.",
    },
    {
        "role_key": "automation_workflow_developer",
        "title": "Automation / Workflow Developer",
        "description": "Automates business workflows with scripts, APIs, AI steps, and human review loops.",
        "role_family": "automation",
        "ai_exposure": "medium",
        "entry_path_difficulty": "low",
        "recommended_for": ["operations", "conversation design", "process mapping", "stakeholder discovery"],
        "required_skills": ["python", "apis", "sql", "workflow tools", "llm apis", "monitoring"],
        "proof_projects": [
            "Document triage workflow with human review",
            "Research-to-briefing automation pipeline",
            "Support workflow router with escalation logic",
        ],
        "risk_notes": "Good entry wedge, but keep building software fundamentals to avoid a low-code ceiling.",
    },
    {
        "role_key": "llm_evaluation_specialist",
        "title": "LLM Evaluation Specialist",
        "description": "Designs and runs evals for AI features, prompts, agents, and safety/product quality.",
        "role_family": "ai_product",
        "ai_exposure": "high",
        "entry_path_difficulty": "medium",
        "recommended_for": ["conversation design", "taxonomy", "quality assurance", "research"],
        "required_skills": ["python", "evals", "data labeling", "sql", "prompt design", "statistics basics"],
        "proof_projects": [
            "Evaluation suite for support assistant responses",
            "Dataset and rubric for conversation failure modes",
            "Dashboard comparing model/prompt variants",
        ],
        "risk_notes": "Pair eval skill with implementation skill so the path can grow into engineering.",
    },
    {
        "role_key": "software_qa_ai_tools",
        "title": "Software QA for AI Tools",
        "description": "Tests AI-heavy software, including non-deterministic behavior, regressions, and edge cases.",
        "role_family": "software",
        "ai_exposure": "medium",
        "entry_path_difficulty": "low",
        "recommended_for": ["quality", "conversation edge cases", "test design"],
        "required_skills": ["testing", "python", "typescript basics", "bug reports", "evals", "apis"],
        "proof_projects": [
            "Regression test suite for an AI assistant",
            "Bug reproduction reports for open-source AI tools",
            "Automated eval harness with pass/fail criteria",
        ],
        "risk_notes": "Useful bridge, but continue toward developer ownership if software development is the target.",
    },
    {
        "role_key": "technical_product_manager_ai",
        "title": "Technical Product Manager for AI",
        "description": "Defines AI product requirements, eval criteria, and delivery tradeoffs with engineering teams.",
        "role_family": "ai_product",
        "ai_exposure": "high",
        "entry_path_difficulty": "medium",
        "recommended_for": ["product thinking", "stakeholder discovery", "conversation design"],
        "required_skills": ["apis", "llm literacy", "evals", "analytics", "technical writing", "roadmapping"],
        "proof_projects": [
            "AI feature PRD with eval plan and working prototype",
            "Competitive evidence review for an AI feature claim",
            "User workflow analysis with technical implementation sketch",
        ],
        "risk_notes": "Good adjacent path, but not a substitute if your goal is hands-on software development.",
    },
]


DEFAULT_PROFILE = {
    "label": "Conversation designer to AI/software role",
    "current_role": "Conversation designer",
    "target_direction": "Become a software developer through AI/product engineering work",
    "location": "",
    "constraints": {"hours_per_week": 8, "budget": "low", "preference": "portfolio-led transition"},
    "skills": [
        {"name": "conversation design", "level": "strong", "evidence": "current role"},
        {"name": "ux writing", "level": "strong", "evidence": "current role"},
        {"name": "prompt design", "level": "medium", "evidence": "AI workflow experience"},
        {"name": "user flows", "level": "strong", "evidence": "current role"},
        {"name": "stakeholder discovery", "level": "medium", "evidence": "current role"},
    ],
    "preferences": {"risk_tolerance": "medium", "target_style": "hybrid technical/product"},
}


IMPACT_COPY = {
    "automates": {
        "label": "Automates routine work",
        "meaning": "AI is taking over repeatable parts of the workflow, so the defensible skill is deciding what should happen, checking output quality, and handling exceptions.",
        "action": "Show that you can design the workflow, not just produce the first draft.",
    },
    "augments": {
        "label": "Augments the role",
        "meaning": "AI makes the role faster but also raises expectations for judgment, iteration speed, and technical collaboration.",
        "action": "Use AI tools openly, then show the tests, decisions, and failure handling behind the output.",
    },
    "raises_bar": {
        "label": "Raises the entry bar",
        "meaning": "AI reduces the value of tutorial-level output. Hiring signal moves toward shipped projects, debugging ability, evals, and domain judgment.",
        "action": "Build fewer, stronger portfolio pieces with tests, edge cases, and a clear product reason.",
    },
    "creates_demand": {
        "label": "Creates demand",
        "meaning": "New AI capabilities create work around integration, evaluation, workflow design, governance, and user experience.",
        "action": "Aim at hybrid AI product/software roles where your conversation-design background is an advantage.",
    },
    "reduces_demand": {
        "label": "Reduces demand",
        "meaning": "Some work is becoming easier to buy or automate, so generic execution is less protected.",
        "action": "Move toward ownership of systems, quality, user outcomes, and cross-functional decisions.",
    },
    "unclear": {
        "label": "Signal unclear",
        "meaning": "The evidence does not yet say whether this changes demand, skill expectations, or the role path.",
        "action": "Treat it as a watch item, not a career decision.",
    },
}


ROLE_FUTURES = {
    "conversational_ai_developer": {
        "outlook_label": "Growing, but moving away from prompt-only work",
        "summary": "The durable version of this role is not writing prompts in isolation. It is building assistants, dialogue systems, handoff logic, integrations, evals, and recovery paths that work in real user workflows.",
        "opportunities": [
            "Conversation design becomes stronger when paired with APIs, state, testing, and analytics.",
            "Companies still need people who understand turn-taking, ambiguity, repair, escalation, and user trust.",
            "Support, onboarding, research, sales, and internal tools all need AI workflows that are more than chat boxes.",
        ],
        "risks": [
            "Prompt-only roles are likely to commoditize.",
            "Simple chatbot work can be absorbed by vendor tools.",
            "Hiring managers may expect one person to design, prototype, evaluate, and ship.",
        ],
        "durable_skills": [
            "stateful conversation design",
            "LLM APIs",
            "fallback and escalation design",
            "evals",
            "SQL/data basics",
            "product analytics",
        ],
    },
    "ai_application_developer": {
        "outlook_label": "Strong path if projects prove real software judgment",
        "summary": "AI app developers will be valuable when they can turn model capabilities into reliable workflows. The weak version is wrapper apps. The strong version owns data, UX, integrations, evals, deployment, and failure states.",
        "opportunities": [
            "AI lets a transitioning developer build useful prototypes faster than before.",
            "Domain workflow knowledge can beat generic coding practice when the app solves a real problem.",
            "Evals and reliability are becoming core software skills for AI products.",
        ],
        "risks": [
            "Generic AI wrappers are easy to copy.",
            "Junior tasks are increasingly AI-assisted, so tutorial portfolios carry less signal.",
            "You need enough fundamentals to debug when AI-generated code fails.",
        ],
        "durable_skills": [
            "Python",
            "TypeScript",
            "APIs",
            "SQL",
            "testing",
            "deployment",
            "LLM evals",
        ],
    },
    "ai_ux_engineer": {
        "outlook_label": "Good hybrid path if design taste becomes working software",
        "summary": "AI UX engineering is strongest when design judgment turns into functioning prototypes, instrumentation, prompt/eval variants, and product decisions that engineers can trust.",
        "opportunities": [
            "Conversation design and UX writing transfer directly into AI product quality.",
            "Rapid AI prototyping rewards people who can test interaction ideas quickly.",
            "Teams need people who can explain failure modes in product terms.",
        ],
        "risks": [
            "Design-only AI roles can get squeezed by prototyping tools.",
            "You need implementation depth to avoid being boxed out of engineering ownership.",
            "Taste without measurement is weaker than taste plus evals.",
        ],
        "durable_skills": [
            "React",
            "interaction systems",
            "LLM APIs",
            "eval design",
            "analytics",
            "accessibility",
        ],
    },
}


GENERIC_ROLE_FUTURE = {
    "outlook_label": "Viable, but less linear than the old junior path",
    "summary": "AI changes the route into software by compressing easy implementation work and increasing the value of shipped proof, domain judgment, debugging, and quality evaluation.",
    "opportunities": [
        "AI can speed up practice and prototyping.",
        "Domain expertise can become a wedge into software work.",
        "Small teams value people who can define and build useful workflows.",
    ],
    "risks": [
        "Tutorial-level portfolios are weaker signals than before.",
        "Generic entry-level tasks may shrink or require higher productivity.",
        "AI-generated code still requires debugging and system understanding.",
    ],
    "durable_skills": [
        "software fundamentals",
        "debugging",
        "APIs",
        "testing",
        "product judgment",
        "AI literacy",
    ],
}


ROLE_RISK_PROFILES = {
    "conversation designer": {
        "risk_level": "medium-high",
        "risk_score": 68,
        "summary": "Prompt-only and static conversation-flow work is exposed. The protected version owns product logic, user research, evals, escalation design, analytics, and implementation collaboration.",
        "risk_factors": [
            "Basic prompt and script drafting is easier to automate.",
            "Vendor tools can absorb simple chatbot and FAQ flows.",
            "Teams may expect fewer people to cover design, prototyping, and testing.",
        ],
        "protective_assets": [
            "Deep understanding of user intent, ambiguity, repair, and trust.",
            "Ability to design escalation and fallback behavior.",
            "Domain knowledge about real support or product workflows.",
        ],
    },
    "ux writer": {
        "risk_level": "medium-high",
        "risk_score": 66,
        "summary": "Commodity copy generation is exposed. The protected version owns systems, user research, content strategy, product decisions, and measurable quality.",
        "risk_factors": [
            "First-draft copy is increasingly cheap.",
            "Teams may merge content and product design responsibilities.",
            "AI can produce many variants quickly, reducing pure execution value.",
        ],
        "protective_assets": [
            "Voice, structure, user empathy, research synthesis, and quality judgment.",
            "Ability to connect content decisions to product outcomes.",
        ],
    },
    "software developer": {
        "risk_level": "medium",
        "risk_score": 54,
        "summary": "Routine implementation is exposed, especially at entry level. The protected version owns problem framing, debugging, architecture, tests, product tradeoffs, and reliable delivery.",
        "risk_factors": [
            "AI can generate common code patterns and boilerplate.",
            "Junior tasks may require higher productivity than before.",
            "Tutorial-level portfolios are less convincing.",
        ],
        "protective_assets": [
            "Debugging, systems thinking, testing, code review, and production ownership.",
            "Domain-specific workflow knowledge that helps build the right thing.",
        ],
    },
    "professional": {
        "risk_level": "unclear",
        "risk_score": 50,
        "summary": "Risk depends on the mix of routine execution, judgment, relationship work, and technical ownership in the role.",
        "risk_factors": [
            "Routine document, analysis, and production tasks are more automatable.",
            "Roles with weak ownership boundaries may be compressed.",
        ],
        "protective_assets": [
            "Domain judgment, relationship trust, process ownership, and measurable outcomes.",
        ],
    },
}


def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=True)


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def _shorten(text: str | None, max_chars: int = 360) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 1].rstrip() + "..."


def _linkup_api_key() -> str:
    load_dotenv(Path(__file__).parent.parent / ".env")
    return os.getenv("LINKUP_API_KEY", "").strip()


def _domain_for_url(url: str | None) -> str:
    parsed = urlparse(url or "")
    host = parsed.netloc.lower().removeprefix("www.")
    return host


def _expert_source_class(url: str | None, name: str | None = None) -> str:
    domain = _domain_for_url(url)
    if domain in EXPERT_DOMAIN_CLASSES:
        return EXPERT_DOMAIN_CLASSES[domain]
    for known_domain, source_class in EXPERT_DOMAIN_CLASSES.items():
        if domain.endswith("." + known_domain) or known_domain in domain:
            return source_class
    label = (name or domain or "expert source").lower()
    if "stanford" in label or "mit" in label:
        return "academic AI research"
    if "mckinsey" in label or "harvard business" in label:
        return "management research"
    if "oecd" in label or "brookings" in label:
        return "policy analysis"
    if "openai" in label or "anthropic" in label:
        return "AI lab evidence"
    return "expert/industry analysis"


def _query_role_neighbors(target_role: dict[str, Any]) -> str:
    role_key = target_role.get("role_key", "")
    if role_key == "custom_goal":
        return "the target occupation, adjacent entry roles, role-specific tasks, AI-exposed tasks, and market requirements"
    if role_key in {"ai_application_developer", "product_engineer", "full_stack_developer_ai_tools"}:
        return "software developers, product engineers, junior developers, AI application builders"
    if role_key == "ai_ux_engineer":
        return "UX designers, product designers, design engineers, AI product designers"
    if role_key == "conversational_ai_developer":
        return "conversation designers, chatbot developers, AI agents, support automation teams"
    if role_key == "automation_workflow_developer":
        return "workflow automation developers, operations automation, AI agents, business process automation"
    if role_key == "llm_evaluation_specialist":
        return "AI evaluation specialists, model eval engineers, QA for AI systems, AI safety evaluation"
    if role_key == "technical_product_manager_ai":
        return "AI product managers, technical product managers, AI feature owners"
    return "software, AI product, design, and workflow roles"


def _normalize_linkup_results(results: list[dict[str, Any]]) -> list[dict[str, str]]:
    normalized = []
    seen_urls = set()
    for result in results:
        url = result.get("url") or ""
        if url and url in seen_urls:
            continue
        content = result.get("content") or ""
        if not content.strip() or content.strip().lower().startswith("**loading"):
            continue
        seen_urls.add(url)
        normalized.append({
            "title": result.get("name") or result.get("title") or "Untitled source",
            "url": url,
            "source_class": _expert_source_class(url, result.get("name") or result.get("title")),
            "snippet": _shorten(content, 420),
        })
    return normalized


def _linkup_role_search(target_title: str, target_role: dict[str, Any], current_role: str) -> dict[str, Any]:
    api_key = _linkup_api_key()
    query_neighbors = _query_role_neighbors(target_role)
    query = (
        f"Find recent expert and institutional evidence about how generative AI is changing the career path "
        f"for {target_title} and adjacent roles: {query_neighbors}. Include forecasts about task automation, "
        f"skill demand, junior hiring, job displacement versus augmentation, productivity, and skeptical views. "
        f"Prefer organization-level reports, labor-market research, AI lab analysis, policy research, and credible "
        f"technology analysis. Avoid individual social media commentary. Current role context: {current_role}."
    )
    if not api_key:
        return {
            "status": "not_configured",
            "query": query,
            "results": [],
            "summary": "Set LINKUP_API_KEY in .env and regenerate the brief to fetch live expert-source predictions.",
        }

    payload = {
        "q": query,
        "depth": "standard",
        "outputType": "searchResults",
        "includeDomains": EXPERT_SOURCE_DOMAINS,
        "excludeDomains": ["wikipedia.org"],
        "maxResults": 8,
    }
    try:
        response = requests.post(
            LINKUP_SEARCH_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=24,
        )
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as exc:
        logger.warning("Linkup expert search failed: %s", exc)
        return {
            "status": "error",
            "query": query,
            "results": [],
            "summary": f"Linkup expert search failed: {exc.__class__.__name__}.",
        }
    except ValueError as exc:
        logger.warning("Linkup expert search returned invalid JSON: %s", exc)
        return {
            "status": "error",
            "query": query,
            "results": [],
            "summary": "Linkup expert search returned invalid JSON.",
        }

    results = _normalize_linkup_results(data.get("results") or [])
    return {
        "status": "sourced" if results else "no_results",
        "query": query,
        "results": results,
        "summary": (
            f"Found {len(results)} expert-source result{'s' if len(results) != 1 else ''} through Linkup."
            if results else
            "Linkup ran, but did not return enough expert-source signal for this role."
        ),
    }


def _evidence_for_prediction(prediction: dict[str, Any], sources: list[dict[str, str]]) -> list[dict[str, str]]:
    keywords = [kw.lower() for kw in prediction.get("keywords", [])]
    scored = []
    for source in sources:
        haystack = f"{source.get('title', '')} {source.get('snippet', '')} {source.get('source_class', '')}".lower()
        score = sum(1 for keyword in keywords if keyword in haystack)
        if score:
            scored.append((score, source))
    if not scored:
        scored = [(0, source) for source in sources[:2]]
    return [source for _, source in sorted(scored, key=lambda item: item[0], reverse=True)[:3]]


def build_expert_role_predictions(
    target_title: str,
    target_role: dict[str, Any],
    current_role: str,
    extracted_skills: list[str],
) -> dict[str, Any]:
    """Build role-specific AI forecasts, grounded by Linkup sources when configured."""
    role_key = target_role.get("role_key", "")
    search = _linkup_role_search(target_title, target_role, current_role)
    source_classes = sorted({source["source_class"] for source in search["results"]})
    forecast_templates = ROLE_AI_EFFECT_FORECASTS.get(role_key) or [
        {
            "timeframe": "Now to 24 months",
            "role_effect": "Routine execution is less protected",
            "prediction": "AI compresses repeatable production work and raises the value of judgment, systems ownership, domain expertise, testing, and measurable outcomes.",
            "why_it_matters": "The transition plan should prove real workflow ownership rather than generic task completion.",
            "keywords": ["automation", "skills", "productivity", "work", "jobs", "software"],
        }
    ]

    predictions = []
    for template in forecast_templates:
        evidence = _evidence_for_prediction(template, search["results"])
        predictions.append({
            "timeframe": template["timeframe"],
            "role_effect": template["role_effect"],
            "prediction": template["prediction"],
            "why_it_matters": template["why_it_matters"],
            "evidence": evidence,
            "source_backing": "source-backed" if evidence else "needs expert search",
        })

    missing_source_classes = []
    if search["status"] != "sourced":
        missing_source_classes.append("Live expert-source search")
    if not any("labor" in source_class or "policy" in source_class for source_class in source_classes):
        missing_source_classes.append("Labor-market or policy evidence")
    if not any("AI lab" in source_class for source_class in source_classes):
        missing_source_classes.append("AI lab evidence")
    if not any("workplace" in source_class or "management" in source_class for source_class in source_classes):
        missing_source_classes.append("Workplace adoption evidence")
    if not extracted_skills:
        missing_source_classes.append("Detailed CV skill evidence")

    skepticism = [
        "Treat broad productivity forecasts as weak evidence for your specific role until job postings and employer requirements confirm the same skill shift.",
        "A source saying AI boosts productivity is not the same as saying hiring demand will grow for entry-level candidates.",
    ]
    if search["status"] == "sourced":
        skepticism.insert(0, "The expert sources are directional. They still need to be checked against recent role-specific job postings.")

    return {
        "status": search["status"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "role_focus": target_role.get("title", target_title),
        "query": search["query"],
        "summary": search["summary"],
        "source_classes": source_classes,
        "sources": search["results"],
        "predictions": predictions,
        "skepticism": skepticism,
        "missing_source_classes": missing_source_classes,
        "setup_hint": "Add LINKUP_API_KEY to .env and regenerate this brief." if search["status"] == "not_configured" else "",
    }


def build_role_impact_visual(
    target_role: dict[str, Any],
    transferable: list[str],
    missing: list[str],
    expert_predictions: dict[str, Any],
    job_market: dict[str, Any],
) -> dict[str, Any]:
    """Translate role evidence into the visual decision layer shown in the brief."""
    role_key = target_role.get("role_key", "")
    base = ROLE_IMPACT_VISUALS.get(role_key, GENERIC_IMPACT_VISUAL)
    visual = {
        "bottom_line": base["bottom_line"],
        "wedge": base["wedge"],
        "decision": base["decision"],
        "old_route": base["old_route"],
        "ai_route": base["ai_route"],
        "route_points": dict(base["route_points"]),
        "task_impacts": [dict(task) for task in base["task_impacts"]],
    }

    source_count = len(expert_predictions.get("sources", []))
    if expert_predictions.get("status") == "sourced":
        evidence_label = f"{source_count} expert sources"
        evidence_strength = "moderate"
    elif expert_predictions.get("status") == "not_configured":
        evidence_label = "expert search not configured"
        evidence_strength = "missing"
    else:
        evidence_label = "expert search weak"
        evidence_strength = "thin"

    posting_status = job_market.get("status")
    if posting_status == "populated":
        market_label = f"{job_market.get('matching_jobs', 0)} matching local postings"
        market_strength = "moderate"
    elif posting_status == "not_populated":
        market_label = "job tracker empty"
        market_strength = "missing"
    else:
        market_label = "job tracker unavailable"
        market_strength = "missing"

    first_missing = ", ".join(missing[:3]) if missing else "no major missing skill detected"
    strongest_transfer = ", ".join(transferable[:3]) if transferable else "no clear transferable skill extracted"
    visual["readiness"] = [
        {
            "label": "Personal fit",
            "score": min(95, 38 + len(transferable) * 11),
            "status": "strong" if len(transferable) >= 4 else "medium" if len(transferable) >= 2 else "thin",
            "detail": f"Strongest transfer: {strongest_transfer}.",
        },
        {
            "label": "Skill gap",
            "score": max(20, 92 - len(missing) * 9),
            "status": "needs work" if len(missing) >= 4 else "manageable",
            "detail": f"Next missing skills: {first_missing}.",
        },
        {
            "label": "Expert evidence",
            "score": 72 if evidence_strength == "moderate" else 38 if evidence_strength == "thin" else 18,
            "status": evidence_strength,
            "detail": evidence_label,
        },
        {
            "label": "Job-market proof",
            "score": 66 if market_strength == "moderate" else 16,
            "status": market_strength,
            "detail": market_label,
        },
    ]

    visual["legend"] = [
        {"label": "Old route value", "color": "#64748b"},
        {"label": "AI-specific proof value", "color": "#2563eb"},
    ]
    visual["route_shift_labels"] = ["2023", "Now", "12-24m", "3-5y"]
    visual["next_decisions"] = [
        f"Protect the wedge: {visual['wedge']}.",
        "Use expert forecasts as direction, but require job-posting evidence before treating it as market demand.",
        f"Make the next portfolio piece prove: {target_role.get('proof_projects', ['a working AI workflow'])[0]}.",
    ]
    return visual


def build_final_goal_route(
    current_role: str,
    final_goal: str,
    wedge_role: dict[str, Any],
    transferable: list[str],
    missing: list[str],
    expert_predictions: dict[str, Any],
) -> dict[str, Any]:
    """Explain how the next wedge connects to the user's actual final goal."""
    wedge_title = wedge_role.get("title", "AI/software wedge role")
    goal = final_goal or wedge_title
    same_as_wedge = goal.strip().lower() == wedge_title.strip().lower()
    source_status = expert_predictions.get("status", "unknown").replace("_", " ")
    proof_projects = wedge_role.get("proof_projects", [])
    first_project = proof_projects[0] if proof_projects else "one production-shaped AI workflow project"
    second_project = proof_projects[1] if len(proof_projects) > 1 else "one second project showing the same skill in a different workflow"

    if same_as_wedge:
        strategy = (
            f"{wedge_title} is the final goal. The work now is to build proof that makes that title believable."
        )
    elif wedge_role.get("role_key") == "custom_goal":
        strategy = (
            f"Ground AI does not know enough about {goal} yet. First, gather role evidence. Then choose the closest practical first step."
        )
    else:
        strategy = (
            f"Use {wedge_title} as the first step toward {goal}. It gives you proof while you build the rest of the gap."
        )

    direct_route_risk = (
        "Possible, but weak if your CV does not already prove the role."
        if missing else
        "More plausible because the obvious skill gap looks smaller."
    )

    stages = [
        {
            "window": "Now",
            "stage": "Final goal",
            "target": goal,
            "purpose": "Keep this as the destination.",
            "proof": "List what this role repeatedly asks for.",
            "exit_criteria": "You can name the top 5 requirements.",
        },
        {
            "window": "0-3 months",
            "stage": "Nearest wedge",
            "target": wedge_title,
            "purpose": "Start where your current experience gives you leverage.",
            "proof": first_project,
            "exit_criteria": "One artifact proves your old strength plus one new skill.",
        },
        {
            "window": "3-9 months",
            "stage": "Proof stack",
            "target": "Portfolio evidence, not more generic learning",
            "purpose": "Turn learning into proof someone can inspect.",
            "proof": second_project,
            "exit_criteria": "Two projects show decisions, tests/evals, and screenshots.",
        },
        {
            "window": "9-18 months",
            "stage": "Market test",
            "target": f"{wedge_title} / adjacent {goal} roles",
            "purpose": "Apply and track which requirements repeat.",
            "proof": "Applications, interviews, job-posting patterns, and feedback update the route.",
            "exit_criteria": "You know what the market is actually asking for.",
        },
        {
            "window": "18-36 months",
            "stage": "Final-goal positioning",
            "target": goal,
            "purpose": "Move closer to the final title once the proof matches the market.",
            "proof": "Work history, freelance/client proof, or production-style portfolio work aligned to the final role.",
            "exit_criteria": "Your CV already reads like the role.",
        },
    ]

    return {
        "final_goal": goal,
        "nearest_wedge": wedge_title,
        "strategy": strategy,
        "direct_route": {
            "label": "Direct jump",
            "risk": "higher" if missing else "medium",
            "read": direct_route_risk,
        },
        "wedge_route": {
            "label": "Wedge route",
            "risk": "medium",
            "read": f"Use {wedge_title} to build proof, then move closer to {goal}.",
        },
        "stages": stages,
        "goal_gap": {
            "transferable": transferable[:6],
            "missing": missing[:6],
            "evidence_status": source_status,
        },
    }


def mark_job_market_for_custom_goal(job_market: dict[str, Any], target_title: str) -> dict[str, Any]:
    adjusted = dict(job_market or {})
    adjusted["status"] = "not_configured_for_target"
    adjusted["matching_jobs"] = 0
    adjusted["top_titles"] = []
    adjusted["summary"] = (
        f"The local job-pipeline is currently configured for AI/software transition roles, not {target_title}. "
        "To use job-market evidence for this final goal, add target-specific titles and sources to the job pipeline."
    )
    return adjusted


def _col_index(cell_ref: str) -> int:
    letters = re.sub(r"[^A-Z]", "", cell_ref.upper())
    index = 0
    for char in letters:
        index = index * 26 + (ord(char) - ord("A") + 1)
    return max(0, index - 1)


def _xlsx_cell_text(cell: ET.Element, shared_strings: list[str]) -> str:
    ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    cell_type = cell.attrib.get("t", "")
    if cell_type == "inlineStr":
        return "".join(node.text or "" for node in cell.findall(".//x:t", ns)).strip()
    value = cell.find("x:v", ns)
    raw = value.text if value is not None else ""
    if cell_type == "s" and raw.isdigit():
        idx = int(raw)
        return shared_strings[idx] if 0 <= idx < len(shared_strings) else ""
    return (raw or "").strip()


def _read_xlsx_sheet(path: Path, sheet_index: int = 1) -> list[dict[str, str]]:
    if not path.exists():
        return []
    ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as archive:
        shared_strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            shared_strings = ["".join(node.text or "" for node in item.findall(".//x:t", ns)) for item in root.findall("x:si", ns)]

        sheet_name = f"xl/worksheets/sheet{sheet_index}.xml"
        if sheet_name not in archive.namelist():
            return []
        root = ET.fromstring(archive.read(sheet_name))

    rows = []
    for row in root.findall(".//x:row", ns):
        values: list[str] = []
        for cell in row.findall("x:c", ns):
            idx = _col_index(cell.attrib.get("r", ""))
            while len(values) <= idx:
                values.append("")
            values[idx] = _xlsx_cell_text(cell, shared_strings)
        rows.append(values)
    if not rows:
        return []
    headers = [h.strip() for h in rows[0]]
    result = []
    for row in rows[1:]:
        data = {headers[i]: row[i] if i < len(row) else "" for i in range(len(headers)) if headers[i]}
        if any(value for value in data.values()):
            result.append(data)
    return result


def _load_job_pipeline_preferences() -> dict[str, Any]:
    if not JOB_PIPELINE_PREFERENCES.exists():
        return {}
    try:
        import yaml

        with JOB_PIPELINE_PREFERENCES.open("r", encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    except Exception:
        return {}


def load_job_pipeline_market_snapshot(target_title: str, target_role_key: str | None = None) -> dict[str, Any]:
    preferences = _load_job_pipeline_preferences()
    suggested = _read_xlsx_sheet(JOB_PIPELINE_APPLICATIONS, sheet_index=1)
    rejected = _read_xlsx_sheet(JOB_PIPELINE_APPLICATIONS, sheet_index=2)
    target_tokens = {
        token for token in re.findall(r"[a-z0-9]+", (target_title or "").lower())
        if len(token) >= 3
    }
    role_tokens = {
        token for token in re.findall(r"[a-z0-9]+", (target_role_key or "").replace("_", " ").lower())
        if len(token) >= 3
    }
    query_tokens = target_tokens | role_tokens

    def matches(row: dict[str, str]) -> bool:
        haystack = " ".join([
            row.get("title", ""),
            row.get("match_notes", ""),
            row.get("source", ""),
        ]).lower()
        return bool(query_tokens and any(token in haystack for token in query_tokens))

    matching = [row for row in suggested if matches(row)]
    scores = []
    for row in matching or suggested:
        try:
            scores.append(float(row.get("match_score") or 0))
        except ValueError:
            continue

    configured_titles = [str(title) for title in preferences.get("positions", []) if str(title).strip()]
    enabled_sources = [str(source) for source in preferences.get("enabled_sources", []) if str(source).strip()]
    locations = [str(location) for location in preferences.get("locations", []) if str(location).strip()]
    top_titles = []
    for row in (matching or suggested)[:5]:
        if row.get("title"):
            top_titles.append({
                "title": row.get("title", ""),
                "company": row.get("company", ""),
                "source": row.get("source", ""),
                "location": row.get("location", ""),
                "match_score": row.get("match_score", ""),
                "status": row.get("approval_status", "") or row.get("application_status", ""),
            })

    total = len(suggested)
    status = "not_configured"
    if JOB_PIPELINE_ROOT.exists():
        status = "not_populated" if total == 0 else "populated"

    return {
        "status": status,
        "pipeline_path": str(JOB_PIPELINE_ROOT),
        "tracker_path": str(JOB_PIPELINE_APPLICATIONS),
        "configured_titles": configured_titles,
        "enabled_sources": enabled_sources,
        "locations": locations,
        "total_tracked_jobs": total,
        "matching_jobs": len(matching),
        "rejected_jobs": len(rejected),
        "average_match_score": round(sum(scores) / len(scores), 1) if scores else None,
        "top_titles": top_titles,
        "summary": (
            "Local job-pipeline integration is present, but the tracker has no job rows yet."
            if status == "not_populated"
            else f"Local job-pipeline tracker has {total} suggested jobs and {len(matching)} target-matching rows."
            if status == "populated"
            else "No local job-pipeline folder was found."
        ),
    }


def extract_text_from_cv(filename: str, content: bytes) -> tuple[str, str | None]:
    """Best-effort local CV text extraction. No external API calls."""
    suffix = Path(filename or "").suffix.lower()
    if suffix in {".txt", ".md", ".csv"}:
        for encoding in ["utf-8", "utf-16", "latin-1"]:
            try:
                return content.decode(encoding, errors="ignore").strip(), None
            except Exception:
                continue
        return "", "Could not decode text file."

    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
            from io import BytesIO

            reader = PdfReader(BytesIO(content))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            return text.strip(), None if text.strip() else "PDF parsed, but no text was extracted."
        except Exception as exc:
            return "", f"PDF parsing failed: {exc}"

    return "", "Unsupported file type. Use PDF, TXT, MD, or paste profile text."


def extract_profile_signals(cv_text: str) -> dict[str, Any]:
    text = (cv_text or "").lower()
    found = []
    for skill, aliases in SKILL_KEYWORDS.items():
        if any(alias in text for alias in aliases):
            found.append(skill)

    role_guess = "Professional"
    role_patterns = [
        ("Conversation designer", ["conversation designer", "conversation design"]),
        ("UX writer", ["ux writer", "ux writing"]),
        ("Content designer", ["content designer", "content design"]),
        ("Product designer", ["product designer", "product design"]),
        ("Product manager", ["product manager", "product owner"]),
        ("Software developer", ["software developer", "software engineer", "frontend developer"]),
        ("QA tester", ["qa tester", "quality assurance", "test engineer"]),
    ]
    for label, aliases in role_patterns:
        if any(alias in text for alias in aliases):
            role_guess = label
            break

    lines = [line.strip() for line in (cv_text or "").splitlines() if line.strip()]
    headline = lines[0][:120] if lines else role_guess
    return {
        "role_guess": role_guess,
        "headline": headline,
        "skills": sorted(found),
        "text_length": len(cv_text or ""),
    }


def match_target_role(target_title: str) -> dict[str, Any]:
    seed_career_roles()
    target = (target_title or "").lower()
    scored = []
    for role in ROLE_SEEDS:
        haystack = " ".join([
            role["role_key"].replace("_", " "),
            role["title"],
            role["description"],
            " ".join(role["recommended_for"]),
            " ".join(role["required_skills"]),
        ]).lower()
        score = 0
        for token in re.findall(r"[a-z0-9]+", target):
            if len(token) < 3:
                continue
            if token in haystack:
                score += 1
        if "developer" in target and "developer" in role["title"].lower():
            score += 3
        if "software" in target and role["role_family"] == "software":
            score += 3
        if "ai" in target and role["ai_exposure"] == "high":
            score += 2
        if "conversation" in target and "conversation design" in role["recommended_for"]:
            score += 4
        scored.append((score, role))

    best_score, best = max(scored, key=lambda item: item[0]) if scored else (0, ROLE_SEEDS[0])
    if best_score <= 0:
        return {
            "role_key": "custom_goal",
            "title": "Evidence sprint",
            "description": f"Ground AI does not have a seeded role model for {target_title}. First step: learn what the role really asks for.",
            "role_family": "custom",
            "ai_exposure": "medium",
            "entry_path_difficulty": "unknown",
            "recommended_for": ["role research", "market evidence", "portfolio proof"],
            "required_skills": [],
            "proof_projects": [
                f"Collect 20 recent {target_title} job posts and list repeated requirements",
                f"Build one small project relevant to {target_title}",
                "Talk to or shadow people close to the role",
            ],
            "risk_notes": "This target is outside the seeded AI/software role map, so the first useful move is evidence gathering before committing to a wedge.",
            "match_score": 0,
            "match_confidence": "custom",
        }

    role = dict(best)
    role["required_skills"] = list(best["required_skills"])
    role["proof_projects"] = list(best["proof_projects"])
    role["recommended_for"] = list(best["recommended_for"])
    role["match_score"] = best_score
    role["match_confidence"] = "seeded"
    return role


def _skill_gap_for_target(extracted_skills: list[str], role: dict[str, Any]) -> tuple[list[str], list[str]]:
    normalized = {skill.lower() for skill in extracted_skills}
    required = [skill.lower() for skill in role.get("required_skills", [])]
    transferable = sorted(
        skill for skill in normalized
        if skill in set(required)
        or skill in {"conversation design", "ux writing", "prompt design", "user research", "stakeholder discovery", "product thinking"}
    )
    missing = [skill for skill in required if skill not in normalized]
    return transferable, missing


def build_ai_risk_profile(current_role: str, target_role: dict[str, Any], extracted_skills: list[str]) -> dict[str, Any]:
    current_key = (current_role or "professional").strip().lower()
    current = ROLE_RISK_PROFILES.get(current_key)
    if not current:
        if "conversation" in current_key:
            current = ROLE_RISK_PROFILES["conversation designer"]
        elif "writer" in current_key or "content" in current_key:
            current = ROLE_RISK_PROFILES["ux writer"]
        elif "developer" in current_key or "engineer" in current_key:
            current = ROLE_RISK_PROFILES["software developer"]
        else:
            current = ROLE_RISK_PROFILES["professional"]

    target_exposure = {"high": 62, "medium": 48, "low": 35}.get(target_role.get("ai_exposure"), 50)
    target_score = max(25, target_exposure - 8) if target_role.get("role_family") in {"ai_product", "software"} else target_exposure
    risk_direction = "lower" if target_score < current["risk_score"] else "higher" if target_score > current["risk_score"] else "similar"
    skill_set = set(extracted_skills)
    has_builder_signals = bool(skill_set & {"python", "typescript", "apis", "sql", "testing", "llm apis", "evals"})

    protective_moves = [
        "Move from producing AI outputs to owning AI workflows: inputs, state, decisions, fallbacks, evaluation, and handoff.",
        "Keep a public proof trail: problem framing, tradeoffs, bugs, tests, evals, and what changed after feedback.",
        "Build around a domain you understand, because generic AI demos are easy to copy.",
        "Use AI as a collaborator, but make your judgment visible in the final artifact.",
    ]
    if not has_builder_signals:
        protective_moves.insert(1, "Add a builder floor: one language, APIs, SQL, testing, and deployment.")

    staying_ahead = [
        {
            "horizon": "This month",
            "move": "Audit your current work for routine tasks AI can draft, then redesign your role around review, systems, and outcomes.",
        },
        {
            "horizon": "Next 3 months",
            "move": "Ship one AI workflow project that solves a real problem from your current domain.",
        },
        {
            "horizon": "Next 6-12 months",
            "move": "Turn that project into evidence: tests, metrics, a short case study, and a version history.",
        },
        {
            "horizon": "Ongoing",
            "move": "Build a small public surface area: notes, teardown posts, demos, or templates that prove taste and technical judgment.",
        },
    ]

    opportunity_map = [
        {
            "type": "Portfolio asset",
            "idea": "AI workflow teardown and rebuild",
            "why": "Shows product judgment plus implementation, not just prompting.",
            "risk": "low",
        },
        {
            "type": "Freelance wedge",
            "idea": "Conversation audit for AI support flows",
            "why": "Uses current strengths while moving toward AI implementation work.",
            "risk": "medium",
        },
        {
            "type": "Productized service",
            "idea": "Small eval pack for support assistants",
            "why": "Companies need quality checks as AI workflows spread.",
            "risk": "medium",
        },
        {
            "type": "Micro-product",
            "idea": "Template or tool for fallback/handoff design",
            "why": "Can become proof, lead magnet, or side income if the niche is real.",
            "risk": "high",
        },
    ]

    income_streams = [
        {
            "name": "Main transition role",
            "path": target_role.get("title", "Target role"),
            "timeframe": "9-18 months",
            "fit": "core",
            "note": "Primary goal: prove enough engineering depth to be hired into the target path.",
        },
        {
            "name": "Consulting/freelance bridge",
            "path": "AI conversation/workflow audit",
            "timeframe": "1-6 months",
            "fit": "near-term",
            "note": "Best if you can package your existing expertise into a clear audit or implementation sprint.",
        },
        {
            "name": "Proof-product",
            "path": "Templates, eval rubrics, or small tools",
            "timeframe": "3-12 months",
            "fit": "experimental",
            "note": "Useful for reputation and learning even if it does not become meaningful income quickly.",
        },
    ]

    return {
        "current_role_risk": current,
        "target_role_risk": {
            "risk_level": "medium" if target_score >= 50 else "medium-low",
            "risk_score": target_score,
            "summary": f"{target_role.get('title', 'The target role')} is still affected by AI, but the risk is more manageable if you own workflows, reliability, and product outcomes.",
        },
        "risk_direction": risk_direction,
        "risk_summary": (
            f"Current role risk: {current['risk_level']}. "
            f"The target path looks {risk_direction} risk if you move toward workflow ownership, implementation, evals, and proof."
        ),
        "protective_moves": protective_moves,
        "staying_ahead": staying_ahead,
        "opportunity_map": opportunity_map,
        "income_streams": income_streams,
        "mindset": (
            "Do not wait for one perfect ladder. Build proof, test small opportunities, and let market feedback shape the next move."
        ),
    }


def build_career_path_brief(cv_text: str, target_title: str, source_filename: str | None = None) -> dict[str, Any]:
    profile = get_or_create_default_profile()
    signals = extract_profile_signals(cv_text)
    target_role = match_target_role(target_title)
    transferable, missing = _skill_gap_for_target(signals["skills"], target_role)
    ai_risk = build_ai_risk_profile(signals["role_guess"], target_role, signals["skills"])

    if target_role.get("role_key") == "custom_goal":
        verdict = "unclear"
    elif not signals["skills"]:
        verdict = "unclear"
    elif len(transferable) >= 3 and target_role["entry_path_difficulty"] != "high":
        verdict = "strong_wedge"
    elif target_role["entry_path_difficulty"] == "high" and len(missing) >= 5:
        verdict = "viable_but_hard"
    else:
        verdict = "viable_but_hard"

    target_role_key = target_role["role_key"]
    path_context = get_ai_path_context(target_role_key)
    impact_claims = get_career_impact_claims(target_role_key, limit=4)
    job_market = load_job_pipeline_market_snapshot(target_title, target_role_key)
    if target_role_key == "custom_goal":
        job_market = mark_job_market_for_custom_goal(job_market, target_title)
    expert_predictions = build_expert_role_predictions(target_title, target_role, signals["role_guess"], signals["skills"])
    role_impact_visual = build_role_impact_visual(target_role, transferable, missing, expert_predictions, job_market)
    final_goal_route = build_final_goal_route(
        signals["role_guess"],
        target_title,
        target_role,
        transferable,
        missing,
        expert_predictions,
    )
    evidence_balance = [
        {
            "label": "Transferable skill fit",
            "status": "strong" if len(transferable) >= 3 else "thin",
            "detail": f"{len(transferable)} relevant skill signals found in the CV/profile text.",
        },
        {
            "label": "Learning feasibility",
            "status": "moderate" if target_role["entry_path_difficulty"] == "medium" else target_role["entry_path_difficulty"],
            "detail": f"Entry difficulty is rated {target_role['entry_path_difficulty']} for {target_role['title']}.",
        },
        {
            "label": "AI disruption pressure",
            "status": "high" if target_role["ai_exposure"] == "high" else "moderate",
            "detail": "AI changes proof expectations: shipped workflows, tests, evals, and debugging matter more than tutorial completion.",
        },
        {
            "label": "Local job-posting evidence",
            "status": "missing" if job_market["status"] == "not_populated" else "moderate" if job_market["status"] == "populated" else "not configured",
            "detail": job_market["summary"],
        },
        {
            "label": "Source-backed assumptions",
            "status": "moderate" if expert_predictions["status"] == "sourced" else "missing",
            "detail": expert_predictions["summary"],
        },
    ]
    missing_evidence = []
    if expert_predictions["status"] != "sourced":
        missing_evidence.append(expert_predictions["summary"])
    if len(cv_text or "") < 500:
        missing_evidence.append("CV/profile text is short, so skill extraction may be incomplete.")
    if job_market["status"] == "not_configured_for_target":
        missing_evidence.append(job_market["summary"])
    elif job_market["status"] == "not_populated":
        missing_evidence.append("Local job-pipeline is wired in, but applications.xlsx has no job rows yet. Run the job discovery pipeline to populate live market evidence.")
    elif job_market["status"] == "not_configured":
        missing_evidence.append("No local job-pipeline tracker was found, so job-posting evidence is missing.")

    brief = {
        "current_role": signals["role_guess"],
        "headline": signals["headline"],
        "target_title": target_title,
        "matched_role": target_role,
        "verdict": verdict,
        "verdict_label": {
            "strong_wedge": "Strong starting angle",
            "viable_but_hard": "Viable but hard",
            "risky": "Risky",
            "unclear": "Unclear",
        }.get(verdict, verdict.replace("_", " ").title()),
        "summary": (
            f"{target_title} is outside the current AI/software role map. Start with role evidence, then choose the closest practical first step."
            if target_role.get("role_key") == "custom_goal"
            else
            f"Use your existing edge first, then prove the missing skills with working projects and market evidence."
        ),
        "extracted_skills": signals["skills"],
        "transferable_skills": transferable,
        "missing_skills": missing,
        "path_context": path_context,
        "ai_risk": ai_risk,
        "expert_predictions": expert_predictions,
        "role_impact_visual": role_impact_visual,
        "final_goal_route": final_goal_route,
        "job_market": job_market,
        "evidence_balance": evidence_balance,
        "missing_evidence": missing_evidence,
        "impact_claims": impact_claims,
        "source_inputs": [
            "Uploaded CV/profile text",
            "Ground AI role model",
            "Linkup expert-source search",
            "Local job-pipeline tracker",
            "Career impact claim table",
            "Ground AI source-tier evidence system",
        ],
    }

    conn = _get_db()
    try:
        now = datetime.now(timezone.utc).isoformat()
        cursor = conn.execute(
            """
            INSERT INTO career_path_briefs
                (profile_id, target_title, target_role_key, source_filename,
                 cv_text_preview, extracted_skills_json, transferable_skills_json,
                 missing_skills_json, verdict, brief_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                profile["id"],
                target_title,
                target_role_key,
                source_filename,
                (cv_text or "")[:1000],
                _json(signals["skills"]),
                _json(transferable),
                _json(missing),
                verdict,
                _json(brief),
                now,
                now,
            ),
        )
        conn.commit()
        brief["id"] = cursor.lastrowid
        return brief
    finally:
        conn.close()


def get_latest_career_path_brief(profile_id: int | None = None) -> dict[str, Any] | None:
    conn = _get_db()
    try:
        if profile_id:
            row = conn.execute(
                """
                SELECT * FROM career_path_briefs
                WHERE profile_id = ?
                ORDER BY updated_at DESC LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM career_path_briefs
                ORDER BY updated_at DESC LIMIT 1
                """
            ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["brief"] = _loads(result.get("brief_json"), {})
        return result
    finally:
        conn.close()


def get_career_path_brief(brief_id: int) -> dict[str, Any] | None:
    conn = _get_db()
    try:
        row = conn.execute("SELECT * FROM career_path_briefs WHERE id = ?", (brief_id,)).fetchone()
        if not row:
            return None
        result = dict(row)
        result["brief"] = _loads(result.get("brief_json"), {})
        return result
    finally:
        conn.close()


def _role_seed(role_key: str | None) -> dict[str, Any]:
    if not role_key:
        return {}
    return next((role for role in ROLE_SEEDS if role["role_key"] == role_key), {})


def _timeline_for_role(role_key: str | None) -> list[dict[str, Any]]:
    role = _role_seed(role_key)
    role_title = role.get("title", "software role")
    return [
        {
            "period": "3 years ago",
            "label": "Old linear route",
            "position": 10,
            "headline": "Learn fundamentals, then apply for junior roles.",
            "path": "The common route was courses, small CRUD projects, junior applications, and gradual ticket ownership.",
            "what_mattered": "Syntax, framework familiarity, credentials, and enough portfolio proof to pass junior screens.",
        },
        {
            "period": "Now",
            "label": "AI-compressed route",
            "position": 40,
            "headline": "AI speeds practice but weakens tutorial-level proof.",
            "path": f"For {role_title}, the path is stronger if you build AI workflows that use your domain skills and show implementation depth.",
            "what_mattered": "Shipped behavior, debugging notes, evals, real users/workflows, and clear product judgment.",
        },
        {
            "period": "Next 12-24 months",
            "label": "Higher proof bar",
            "position": 70,
            "headline": "Entry roles expect AI-assisted productivity.",
            "path": "The junior bar moves toward people who can use AI tools while still understanding architecture, testing, data, and failure states.",
            "what_mattered": "Portfolio systems, not demos: integrations, persistence, metrics, error handling, and explainable tradeoffs.",
        },
        {
            "period": "3-5 years",
            "label": "Durable role shape",
            "position": 92,
            "headline": "Routine coding is less protected; ownership is more protected.",
            "path": "The durable path is owning problem framing, workflow design, reliability, evals, integration, and product outcomes.",
            "what_mattered": "Judgment, systems thinking, taste, domain expertise, and evidence that shipped work survives real use.",
        },
    ]


def _transition_stages_for_role(role_key: str | None) -> list[dict[str, Any]]:
    role = _role_seed(role_key)
    role_title = role.get("title", "AI application developer")
    return [
        {
            "window": "0-3 months",
            "stage": "Convert your existing edge",
            "target": "Conversation designer -> AI workflow builder",
            "focus": "Turn conversation flows into working prototypes with APIs, state, and basic persistence.",
            "proof": "One assistant workflow that handles retrieval, fallback, handoff, and logged failure cases.",
            "why_ai_changes_it": "AI lets you build useful prototypes sooner, but the proof must show where the assistant fails and how you handle it.",
        },
        {
            "window": "3-9 months",
            "stage": "Build the technical floor",
            "target": f"AI workflow builder -> {role_title}",
            "focus": "Python or TypeScript, SQL, API design, testing, deployment, and LLM evals.",
            "proof": "A deployed AI workflow app with a small eval dashboard and a written technical breakdown.",
            "why_ai_changes_it": "The old route rewarded learning syntax. The current route rewards being able to ship and debug with AI in the loop.",
        },
        {
            "window": "9-18 months",
            "stage": "Position for hybrid roles",
            "target": f"{role_title} / AI UX engineer / product engineer",
            "focus": "Own a real workflow end to end: user problem, data, UI, model behavior, evaluation, and operational risks.",
            "proof": "Two portfolio projects with tests, metrics, edge cases, and clear product decisions.",
            "why_ai_changes_it": "Hybrid roles are the useful bridge because they value your design judgment while requiring visible engineering depth.",
        },
        {
            "window": "18-36 months",
            "stage": "Widen into broader software",
            "target": "Broader software developer path",
            "focus": "Generalize beyond AI workflows into architecture, maintainability, code review, team delivery, and production ownership.",
            "proof": "Production-style project or work experience showing maintainable code, monitoring, and iteration over time.",
            "why_ai_changes_it": "Generic junior tasks may be thinner; stronger candidates show they can own systems and make tradeoffs.",
        },
    ]


def _path_graph() -> dict[str, Any]:
    return {
        "labels": ["2023", "Now", "12-24m", "3-5y"],
        "series": [
            {
                "label": "Generic junior route",
                "description": "Tutorials, clone apps, broad junior applications",
                "color": "#64748b",
                "points": "34,54 160,66 286,78 412,88",
            },
            {
                "label": "AI/domain wedge",
                "description": "Conversation design plus AI workflows, evals, and shipping proof",
                "color": "#2563eb",
                "points": "34,90 160,68 286,48 412,32",
            },
            {
                "label": "Proof bar",
                "description": "How much evidence employers need before trusting the transition",
                "color": "#ea580c",
                "points": "34,76 160,58 286,42 412,28",
            },
        ],
    }


def get_ai_path_context(target_role_key: str | None) -> dict[str, Any]:
    role = _role_seed(target_role_key)
    role_key = role.get("role_key") or target_role_key or ""
    future = ROLE_FUTURES.get(role_key, GENERIC_ROLE_FUTURE)
    role_title = role.get("title", "Target role")
    return {
        "role_key": role_key,
        "role_title": role_title,
        "path_shift_summary": (
            "AI does not remove the need to learn software fundamentals. It changes the route: "
            "less value in proving you can follow tutorials, more value in proving you can frame a problem, "
            "build a working workflow, test it, and explain where AI helps or fails."
        ),
        "timeline": _timeline_for_role(role_key),
        "transition_stages": _transition_stages_for_role(role_key),
        "path_graph": _path_graph(),
        "role_future": future,
        "plan_adjustments": [
            "Use AI to accelerate learning, but keep a visible record of your design choices, bugs, and fixes.",
            "Prefer AI/product workflow projects over generic clone apps because they preserve your conversation-design leverage.",
            "Add evals, edge cases, and failure handling to every portfolio project.",
            "Aim first at hybrid AI product/software roles, then widen toward broader software roles as implementation proof gets stronger.",
        ],
    }


def decorate_impact_signal(signal: dict[str, Any]) -> dict[str, Any]:
    result = dict(signal)
    impact_type = result.get("impact_type") or "unclear"
    copy = IMPACT_COPY.get(impact_type, IMPACT_COPY["unclear"])
    result["impact_label"] = copy["label"]
    result["impact_meaning"] = copy["meaning"]
    result["impact_action"] = copy["action"]
    return result


def get_career_impact_claims(target_role_key: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
    conn = _get_db()
    try:
        params: list[Any] = []
        role_filter = ""
        if target_role_key:
            role_filter = "AND cis.affected_role_key = ?"
            params.append(target_role_key)

        rows = conn.execute(
            f"""
            SELECT cis.*, t.slug, t.title, t.item_count,
                   tc.claim_text, tc.status AS claim_status,
                   tc.confidence AS claim_confidence,
                   tc.evidence_level, tc.verdict_summary,
                   cr.title AS role_title
            FROM career_impact_signals cis
            JOIN topics t ON t.id = cis.topic_id
            LEFT JOIN topic_claims tc ON tc.id = cis.claim_id
            LEFT JOIN career_roles cr ON cr.role_key = cis.affected_role_key
            WHERE t.status = 'active'
              {role_filter}
            ORDER BY cis.confidence DESC, cis.created_at DESC
            """,
            params,
        ).fetchall()

        if not rows and target_role_key:
            rows = conn.execute(
                """
                SELECT cis.*, t.slug, t.title, t.item_count,
                       tc.claim_text, tc.status AS claim_status,
                       tc.confidence AS claim_confidence,
                       tc.evidence_level, tc.verdict_summary,
                       cr.title AS role_title
                FROM career_impact_signals cis
                JOIN topics t ON t.id = cis.topic_id
                LEFT JOIN topic_claims tc ON tc.id = cis.claim_id
                LEFT JOIN career_roles cr ON cr.role_key = cis.affected_role_key
                WHERE t.status = 'active'
                ORDER BY cis.confidence DESC, cis.created_at DESC
                """,
            ).fetchall()
    finally:
        conn.close()

    grouped: dict[int, dict[str, Any]] = {}
    for row in rows:
        data = decorate_impact_signal(dict(row))
        claim_id = data.get("claim_id") or data.get("topic_id")
        item = grouped.setdefault(claim_id, {
            "claim_id": claim_id,
            "topic_id": data.get("topic_id"),
            "slug": data.get("slug"),
            "title": data.get("title"),
            "claim_text": data.get("claim_text") or data.get("title"),
            "claim_status": data.get("claim_status") or "unknown",
            "claim_confidence": float(data.get("claim_confidence") or data.get("confidence") or 0.0),
            "evidence_level": data.get("evidence_level") or "none",
            "verdict_summary": data.get("verdict_summary") or "",
            "item_count": data.get("item_count") or 0,
            "impact_type": data.get("impact_type") or "unclear",
            "impact_label": data["impact_label"],
            "impact_meaning": data["impact_meaning"],
            "impact_action": data["impact_action"],
            "affected_skills": [],
            "affected_roles": [],
        })
        if data.get("affected_skill") and data["affected_skill"] not in item["affected_skills"]:
            item["affected_skills"].append(data["affected_skill"])
        role_name = data.get("role_title") or str(data.get("affected_role_key") or "").replace("_", " ")
        if role_name and role_name not in item["affected_roles"]:
            item["affected_roles"].append(role_name)

    return list(grouped.values())[:limit]


def seed_career_roles() -> int:
    conn = _get_db()
    inserted = 0
    try:
        for role in ROLE_SEEDS:
            conn.execute(
                """
                INSERT INTO career_roles
                    (role_key, title, description, role_family, ai_exposure,
                     entry_path_difficulty, recommended_for_json,
                     required_skills_json, proof_projects_json, risk_notes,
                     updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(role_key) DO UPDATE SET
                    title = excluded.title,
                    description = excluded.description,
                    role_family = excluded.role_family,
                    ai_exposure = excluded.ai_exposure,
                    entry_path_difficulty = excluded.entry_path_difficulty,
                    recommended_for_json = excluded.recommended_for_json,
                    required_skills_json = excluded.required_skills_json,
                    proof_projects_json = excluded.proof_projects_json,
                    risk_notes = excluded.risk_notes,
                    updated_at = excluded.updated_at
                """,
                (
                    role["role_key"],
                    role["title"],
                    role["description"],
                    role["role_family"],
                    role["ai_exposure"],
                    role["entry_path_difficulty"],
                    _json(role["recommended_for"]),
                    _json(role["required_skills"]),
                    _json(role["proof_projects"]),
                    role["risk_notes"],
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            inserted += 1
        conn.commit()
        return inserted
    finally:
        conn.close()


def get_or_create_default_profile() -> dict[str, Any]:
    conn = _get_db()
    try:
        row = conn.execute("SELECT * FROM career_profiles ORDER BY id LIMIT 1").fetchone()
        if row:
            return dict(row)

        cursor = conn.execute(
            """
            INSERT INTO career_profiles
                (label, current_role, target_direction, location,
                 constraints_json, skills_json, preferences_json,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                DEFAULT_PROFILE["label"],
                DEFAULT_PROFILE["current_role"],
                DEFAULT_PROFILE["target_direction"],
                DEFAULT_PROFILE["location"],
                _json(DEFAULT_PROFILE["constraints"]),
                _json(DEFAULT_PROFILE["skills"]),
                _json(DEFAULT_PROFILE["preferences"]),
                datetime.now(timezone.utc).isoformat(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM career_profiles WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def _profile_skill_names(profile: dict[str, Any]) -> set[str]:
    skills = _loads(profile.get("skills_json"), [])
    return {str(s.get("name", "")).lower() for s in skills if s.get("name")}


def _role_score(profile_skills: set[str], role: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    required = [s.lower() for s in _loads(role.get("required_skills_json"), [])]
    recommended = [s.lower() for s in _loads(role.get("recommended_for_json"), [])]
    overlap_required = sorted(set(required) & profile_skills)
    overlap_recommended = sorted(set(recommended) & profile_skills)
    missing = [s for s in required if s not in profile_skills]

    transfer_fit = min(1.0, (len(overlap_required) * 0.15) + (len(overlap_recommended) * 0.18))
    buildability = {"low": 0.85, "medium": 0.65, "high": 0.45}.get(role["entry_path_difficulty"], 0.55)
    ai_leverage = {"high": 0.85, "medium": 0.65, "low": 0.45}.get(role["ai_exposure"], 0.55)

    hybrid_bonus = 0.12 if any(s in profile_skills for s in ["conversation design", "ux writing", "prompt design"]) and role["role_key"] in {
        "conversational_ai_developer",
        "ai_application_developer",
        "ai_ux_engineer",
        "llm_evaluation_specialist",
    } else 0.0

    generic_penalty = -0.08 if role["role_key"] == "full_stack_developer_ai_tools" else 0.0
    score = (transfer_fit * 0.35) + (buildability * 0.25) + (ai_leverage * 0.25) + 0.10 + hybrid_bonus + generic_penalty
    return round(max(0.0, min(1.0, score)), 2), {
        "overlap_required": overlap_required,
        "overlap_recommended": overlap_recommended,
        "missing_skills": missing[:8],
        "transfer_fit": round(transfer_fit, 2),
        "buildability": buildability,
        "ai_leverage": ai_leverage,
    }


def recommend_target_roles(profile_id: int) -> list[dict[str, Any]]:
    seed_career_roles()
    conn = _get_db()
    try:
        profile = conn.execute("SELECT * FROM career_profiles WHERE id = ?", (profile_id,)).fetchone()
        if not profile:
            return []
        profile_dict = dict(profile)
        profile_skills = _profile_skill_names(profile_dict)
        rows = conn.execute("SELECT * FROM career_roles ORDER BY id").fetchall()
    finally:
        conn.close()

    recommendations = []
    for row in rows:
        role = dict(row)
        score, details = _role_score(profile_skills, role)
        role.update(details)
        role["score"] = score
        role["required_skills"] = _loads(role.get("required_skills_json"), [])
        role["proof_projects"] = _loads(role.get("proof_projects_json"), [])
        role["recommended_for"] = _loads(role.get("recommended_for_json"), [])
        recommendations.append(role)

    return sorted(recommendations, key=lambda r: r["score"], reverse=True)


def _plan_steps_for_role(role: dict[str, Any]) -> list[dict[str, Any]]:
    required = role.get("required_skills") or _loads(role.get("required_skills_json"), [])
    projects = role.get("proof_projects") or _loads(role.get("proof_projects_json"), [])
    return [
        {
            "phase_name": "foundation",
            "title": "Build the engineering base",
            "description": "Learn enough Git, Python, TypeScript, HTTP APIs, SQL, and debugging to build small apps without relying on no-code tools.",
            "skill_targets": [s for s in ["python", "typescript", "apis", "sql", "testing"] if s in required] or required[:4],
            "deliverable": "Three small repo exercises: API client, database CRUD app, and tested utility module.",
            "evidence_required": "GitHub repos with README, setup instructions, and tests or smoke checks.",
            "estimated_weeks": 4,
        },
        {
            "phase_name": "build",
            "title": "Build an AI workflow app",
            "description": "Ship a working app that combines your conversation-design strengths with real implementation.",
            "skill_targets": [s for s in ["llm apis", "react", "deployment", "evals"] if s in required] or required[2:6],
            "deliverable": projects[0] if projects else "Deployed AI workflow app with database persistence.",
            "evidence_required": "Live URL or local demo, source code, architecture notes, and failure-state handling.",
            "estimated_weeks": 5,
        },
        {
            "phase_name": "proof",
            "title": "Prove judgment with evals and edge cases",
            "description": "Show that you can evaluate quality, not just call an AI API.",
            "skill_targets": [s for s in ["evals", "testing", "analytics", "prompt design"] if s in required] or ["evals", "testing"],
            "deliverable": projects[1] if len(projects) > 1 else "Evaluation dashboard or test harness for the app.",
            "evidence_required": "Rubric, example failures, pass/fail metrics, and iteration notes.",
            "estimated_weeks": 3,
        },
        {
            "phase_name": "market",
            "title": "Package the transition",
            "description": "Position yourself for hybrid roles first, then widen toward software roles as your implementation proof gets stronger.",
            "skill_targets": ["portfolio narrative", "technical writing", "interview practice"],
            "deliverable": "Role-specific portfolio page, resume bullets, and target company list.",
            "evidence_required": "Clear before/after skill story and links to working projects.",
            "estimated_weeks": 2,
        },
    ]


def generate_transition_plan(profile_id: int, target_role_key: str) -> dict[str, Any]:
    recommendations = recommend_target_roles(profile_id)
    role = next((r for r in recommendations if r["role_key"] == target_role_key), None)
    if not role:
        raise ValueError(f"Unknown target role: {target_role_key}")

    conn = _get_db()
    try:
        now = datetime.now(timezone.utc).isoformat()
        assumptions = [
            "You can spend around 6-10 focused hours per week.",
            "The fastest path is portfolio-led rather than credential-led.",
            "Hybrid AI/product engineering roles preserve more of your conversation-design leverage than generic junior developer roles.",
        ]
        risks = [
            role.get("risk_notes") or "The role still requires visible implementation proof.",
            "AI tools compress tutorial-level work, so projects must show judgment, evals, and real failure handling.",
        ]
        existing = conn.execute(
            """
            SELECT id FROM transition_plans
            WHERE profile_id = ? AND target_role_key = ?
            ORDER BY updated_at DESC LIMIT 1
            """,
            (profile_id, target_role_key),
        ).fetchone()

        if existing:
            plan_id = existing["id"]
            conn.execute(
                """
                UPDATE transition_plans
                SET plan_title = ?, rationale = ?, confidence = ?,
                    assumptions_json = ?, risks_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    f"Path to {role['title']}",
                    f"This role scores {role['score']:.0%} because it uses existing conversation/product strengths while building implementation depth.",
                    role["score"],
                    _json(assumptions),
                    _json(risks),
                    now,
                    plan_id,
                ),
            )
            conn.execute("DELETE FROM transition_plan_steps WHERE plan_id = ?", (plan_id,))
        else:
            cursor = conn.execute(
                """
                INSERT INTO transition_plans
                    (profile_id, target_role_key, plan_title, rationale, confidence,
                     assumptions_json, risks_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile_id,
                    target_role_key,
                    f"Path to {role['title']}",
                    f"This role scores {role['score']:.0%} because it uses existing conversation/product strengths while building implementation depth.",
                    role["score"],
                    _json(assumptions),
                    _json(risks),
                    now,
                    now,
                ),
            )
            plan_id = cursor.lastrowid

        for idx, step in enumerate(_plan_steps_for_role(role), start=1):
            conn.execute(
                """
                INSERT INTO transition_plan_steps
                    (plan_id, phase_name, sequence_num, title, description,
                     skill_targets_json, deliverable, evidence_required,
                     estimated_weeks, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
                """,
                (
                    plan_id,
                    step["phase_name"],
                    idx,
                    step["title"],
                    step["description"],
                    _json(step["skill_targets"]),
                    step["deliverable"],
                    step["evidence_required"],
                    step["estimated_weeks"],
                ),
            )

        conn.commit()
        return get_transition_plan(plan_id)
    finally:
        conn.close()


def get_transition_plan(plan_id: int) -> dict[str, Any]:
    conn = _get_db()
    try:
        plan = conn.execute("SELECT * FROM transition_plans WHERE id = ?", (plan_id,)).fetchone()
        if not plan:
            return {}
        steps = conn.execute(
            "SELECT * FROM transition_plan_steps WHERE plan_id = ? ORDER BY sequence_num",
            (plan_id,),
        ).fetchall()
        result = dict(plan)
        result["assumptions"] = _loads(result.get("assumptions_json"), [])
        result["risks"] = _loads(result.get("risks_json"), [])
        result["steps"] = []
        for row in steps:
            step = dict(row)
            step["skill_targets"] = _loads(step.get("skill_targets_json"), [])
            result["steps"].append(step)
        return result
    finally:
        conn.close()


def get_latest_plan(profile_id: int, target_role_key: str | None = None) -> dict[str, Any] | None:
    conn = _get_db()
    try:
        if target_role_key:
            row = conn.execute(
                """
                SELECT id FROM transition_plans
                WHERE profile_id = ? AND target_role_key = ?
                ORDER BY updated_at DESC LIMIT 1
                """,
                (profile_id, target_role_key),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT id FROM transition_plans
                WHERE profile_id = ?
                ORDER BY updated_at DESC LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
        return get_transition_plan(row["id"]) if row else None
    finally:
        conn.close()


def refresh_career_impact_signals(updated_only: bool = True) -> dict[str, Any]:
    conn = _get_db()
    try:
        rows = conn.execute(
            """
            SELECT tc.id AS claim_id, tc.topic_id, tc.claim_text, tc.claim_type,
                   tc.status, tc.confidence
            FROM topic_claims tc
            JOIN topics t ON t.id = tc.topic_id
            WHERE t.status = 'active'
            """
        ).fetchall()
        conn.execute("DELETE FROM career_impact_signals")
        inserted = 0
        for row in rows:
            text = (row["claim_text"] or "").lower()
            role_keys = []
            skills = []
            impact = "unclear"
            if row["claim_type"] == "labor" or any(k in text for k in ["job", "developer", "designer", "work"]):
                role_keys = ["product_engineer", "conversational_ai_developer", "ai_application_developer"]
                skills = ["ai literacy", "software fundamentals", "evals"]
                impact = "raises_bar"
            elif row["claim_type"] in {"capability", "quality", "benchmark"}:
                role_keys = ["ai_application_developer", "llm_evaluation_specialist"]
                skills = ["llm apis", "evals", "technical judgment"]
                impact = "creates_demand"

            for role_key in role_keys:
                for skill in skills:
                    conn.execute(
                        """
                        INSERT INTO career_impact_signals
                            (topic_id, claim_id, affected_role_key, affected_skill,
                             impact_type, confidence, summary, evidence_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            row["topic_id"],
                            row["claim_id"],
                            role_key,
                            skill,
                            impact,
                            row["confidence"],
                            f"{row['status']} AI claim may affect {skill} expectations.",
                            _json({"topic_id": row["topic_id"], "claim_id": row["claim_id"]}),
                        ),
                    )
                    inserted += 1
        conn.commit()
        return {"claims_scanned": len(rows), "signals_refreshed": inserted}
    finally:
        conn.close()


def bootstrap_default_career() -> dict[str, Any]:
    seed_career_roles()
    profile = get_or_create_default_profile()
    recommendations = recommend_target_roles(profile["id"])
    plan = get_latest_plan(profile["id"])
    if not plan and recommendations:
        plan = generate_transition_plan(profile["id"], recommendations[0]["role_key"])
    return {"profile": profile, "recommendations": recommendations, "plan": plan}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(bootstrap_default_career(), indent=2))
