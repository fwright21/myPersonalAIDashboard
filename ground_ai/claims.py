"""Claim and evidence intelligence for Ground AI topics."""
from __future__ import annotations

import json
import logging
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ground_ai.tiers import get_source_tier

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "aibriefing.db"

ROLE_VALUES = {
    "primary_claim",
    "independent_evidence",
    "benchmark",
    "practitioner_report",
    "skeptical_analysis",
    "amplification",
    "context",
    "policy_safety",
    "labor_impact",
}

REQUIRED_BY_CLAIM_TYPE = {
    "capability": ["primary_claim", "independent_evidence", "practitioner_report", "skeptical_analysis"],
    "quality": ["primary_claim", "independent_evidence", "practitioner_report", "skeptical_analysis"],
    "benchmark": ["primary_claim", "benchmark", "independent_evidence", "skeptical_analysis"],
    "labor": ["primary_claim", "labor_impact", "practitioner_report", "policy_safety"],
    "safety": ["primary_claim", "policy_safety", "skeptical_analysis", "independent_evidence"],
    "timeline": ["primary_claim", "independent_evidence", "skeptical_analysis"],
    "economic": ["primary_claim", "independent_evidence", "labor_impact"],
    "adoption": ["primary_claim", "practitioner_report", "independent_evidence"],
    "other": ["primary_claim", "independent_evidence", "practitioner_report"],
}


def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _text(*parts: Any) -> str:
    return " ".join(str(p or "") for p in parts).lower()


def _claim_type(topic: dict[str, Any]) -> str:
    text = _text(topic.get("title"), topic.get("description"), topic.get("category"))
    if any(k in text for k in ["job", "work", "developer", "designer", "labor", "employment", "replace"]):
        return "labor"
    if any(k in text for k in ["benchmark", "leaderboard", "score", "eval", "performance"]):
        return "benchmark"
    if any(k in text for k in ["safe", "risk", "policy", "governance", "regulation"]):
        return "safety"
    if any(k in text for k in ["cost", "price", "cheaper", "revenue", "economic"]):
        return "economic"
    if any(k in text for k in ["adoption", "users", "enterprise", "rollout"]):
        return "adoption"
    if topic.get("category") in {"model_release", "tool", "claim"}:
        return "capability"
    return "other"


def _claim_text(topic: dict[str, Any]) -> str:
    title = topic.get("title") or "Untitled AI topic"
    description = topic.get("description") or ""
    if description:
        return f"{title}: {description}"
    category = (topic.get("category") or "claim").replace("_", " ")
    return f"{title} is a concrete AI {category} worth checking against evidence"


def _role_for_item(item: dict[str, Any], tier: int | None) -> str:
    text = _text(item.get("title"), item.get("excerpt"), item.get("classification"))
    source_type = (item.get("source_type") or "").lower()
    classification = item.get("classification")

    if any(k in text for k in ["job", "career", "workforce", "employment", "developer", "designer", "replace"]):
        return "labor_impact"
    if any(k in text for k in ["skeptic", "misleading", "failed", "fails", "problem", "limitation", "not a good", "concern"]):
        return "skeptical_analysis"
    if classification == "skeptical":
        return "skeptical_analysis"
    if classification == "benchmark" or source_type == "arxiv" or any(k in text for k in ["benchmark", "eval", "leaderboard"]):
        return "benchmark"
    if tier == 8:
        return "policy_safety"
    if tier == 7 or source_type == "youtube":
        return "amplification"
    if tier == 6 or source_type in {"hn", "reddit", "github"}:
        return "practitioner_report"
    if classification in {"review", "claim"} and tier in {3, 4, 5}:
        return "independent_evidence"
    if tier == 1 or classification == "announcement":
        return "primary_claim"
    if tier == 2:
        return "benchmark"
    return "context"


def _stance_for_item(item: dict[str, Any], role: str) -> str:
    text = _text(item.get("title"), item.get("excerpt"), item.get("classification"), item.get("sentiment"))
    if role == "skeptical_analysis":
        return "skeptical"
    if any(k in text for k in ["fail", "misleading", "not good", "concern", "skeptic", "worse"]):
        return "skeptical"
    if any(k in text for k in ["but", "however", "mixed", "tradeoff", "limitation"]):
        return "mixed"
    if item.get("sentiment") == "negative":
        return "skeptical"
    if item.get("sentiment") == "positive":
        return "supportive"
    if item.get("classification") in {"hype", "announcement", "claim", "review"}:
        return "supportive"
    return "neutral"


def _evidence_strength(role: str, stance: str) -> str:
    if role == "benchmark":
        return "strong"
    if role in {"independent_evidence", "practitioner_report", "skeptical_analysis", "policy_safety", "labor_impact"}:
        return "moderate"
    if role == "primary_claim":
        return "weak"
    if role == "amplification":
        return "none"
    if stance in {"supportive", "skeptical", "mixed"}:
        return "weak"
    return "none"


def _source_class(item: dict[str, Any], tier: int | None) -> str:
    if item.get("source_type"):
        return item["source_type"]
    if tier == 1:
        return "primary"
    if tier == 2:
        return "benchmark"
    if tier == 3:
        return "journalism"
    if tier == 4:
        return "newsletter"
    if tier == 5:
        return "podcast"
    if tier == 6:
        return "community"
    if tier == 7:
        return "social"
    if tier == 8:
        return "policy"
    return "unrated"


def _status_and_confidence(items: list[dict[str, Any]], claim_type: str) -> tuple[str, float, str, list[str]]:
    if not items:
        return "unknown", 0.0, "none", ["No coverage items attached yet"]

    roles = Counter(i["item_role"] for i in items)
    stances = Counter(i["stance"] for i in items)
    strengths = Counter(i["evidence_strength"] for i in items)
    source_keys = {i["source_name"] for i in items if i.get("source_name")}
    source_classes = {i["source_class"] for i in items if i.get("source_class")}

    missing = [
        role.replace("_", " ")
        for role in REQUIRED_BY_CLAIM_TYPE.get(claim_type, REQUIRED_BY_CLAIM_TYPE["other"])
        if roles[role] == 0
    ]
    missing_messages = [f"No {m} coverage yet" for m in missing]

    evidence_level = "none"
    for level in ["strong", "moderate", "weak"]:
        if strengths[level] > 0:
            evidence_level = level
            break

    diverse_enough = len(source_keys) >= 3 and len(source_classes) >= 2
    has_non_amplification = sum(count for role, count in roles.items() if role != "amplification") > 0

    if not diverse_enough or not has_non_amplification:
        status = "unknown"
    elif strengths["strong"] and stances["skeptical"] and stances["supportive"]:
        status = "mixed"
    elif strengths["strong"] and stances["skeptical"] > stances["supportive"]:
        status = "contradicted"
    elif strengths["strong"] and stances["supportive"] >= stances["skeptical"]:
        status = "supported"
    elif roles["amplification"] >= max(2, roles["independent_evidence"] + roles["benchmark"] + roles["practitioner_report"]) and stances["skeptical"]:
        status = "overhyped"
    elif strengths["moderate"] and stances["supportive"] >= stances["skeptical"]:
        status = "promising"
    elif roles["primary_claim"] or roles["amplification"]:
        status = "early"
    else:
        status = "unknown"

    confidence = min(
        0.95,
        0.15
        + min(len(source_keys), 8) * 0.06
        + min(len(source_classes), 5) * 0.06
        + strengths["strong"] * 0.10
        + strengths["moderate"] * 0.05
        - max(0, len(missing) - 1) * 0.04,
    )
    if status == "unknown":
        confidence = min(confidence, 0.45)

    return status, round(max(confidence, 0.0), 2), evidence_level, missing_messages


def _verdict_summary(status: str, evidence_level: str, missing: list[str]) -> str:
    if status == "supported":
        base = "The claim has meaningful evidence across stronger source classes."
    elif status == "promising":
        base = "The claim looks promising, but the evidence is still incomplete."
    elif status == "early":
        base = "Coverage is still early and leans on primary or amplification sources."
    elif status == "overhyped":
        base = "Amplification is ahead of the available evidence."
    elif status == "contradicted":
        base = "Available stronger evidence challenges the claim."
    elif status == "mixed":
        base = "The evidence is mixed, with credible support and credible skepticism."
    else:
        base = "There is not enough diverse coverage to make a confident call yet."
    if missing:
        return f"{base} Missing: {missing[0]}."
    return f"{base} Evidence level: {evidence_level}."


def _get_topic(conn: sqlite3.Connection, topic_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
    return dict(row) if row else None


def _get_items(conn: sqlite3.Connection, topic_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            ti.id AS topic_item_id,
            ti.relevance_score,
            ti.classification,
            ti.sentiment,
            ti.excerpt,
            COALESCE(ci.source_key, ps.source_name) AS source_name,
            COALESCE(ci.source_type, 'newsletter') AS source_type,
            COALESCE(ci.title, ps.title) AS title,
            COALESCE(ci.summary, ps.summary) AS summary
        FROM topic_items ti
        LEFT JOIN coverage_items ci ON ti.coverage_item_id = ci.id
        LEFT JOIN prediction_sources ps ON ti.coverage_item_id IS NULL AND ti.item_id = ps.id
        WHERE ti.topic_id = ?
        ORDER BY ti.relevance_score DESC
        """,
        (topic_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def refresh_claim_for_topic(topic_id: int) -> dict[str, Any]:
    conn = _get_db()
    try:
        topic = _get_topic(conn, topic_id)
        if not topic:
            return {"topic_id": topic_id, "updated": False, "reason": "missing_topic"}

        claim_type = _claim_type(topic)
        claim_text = _claim_text(topic)
        items = _get_items(conn, topic_id)

        classified_items: list[dict[str, Any]] = []
        for item in items:
            tier_info = get_source_tier(item.get("source_name") or "")
            tier = tier_info.get("tier") if tier_info else None
            role = _role_for_item(item, tier)
            stance = _stance_for_item(item, role)
            strength = _evidence_strength(role, stance)
            source_class = _source_class(item, tier)

            conn.execute(
                """
                UPDATE topic_items
                SET item_role = ?,
                    stance = ?,
                    evidence_strength = ?,
                    source_class = ?,
                    claim_relevance = ?
                WHERE id = ?
                """,
                (
                    role,
                    stance,
                    strength,
                    source_class,
                    item.get("relevance_score") or 0.0,
                    item["topic_item_id"],
                ),
            )

            item.update({
                "item_role": role,
                "stance": stance,
                "evidence_strength": strength,
                "source_class": source_class,
            })
            classified_items.append(item)

        status, confidence, evidence_level, missing = _status_and_confidence(classified_items, claim_type)
        summary = _verdict_summary(status, evidence_level, missing)
        now = datetime.now(timezone.utc).isoformat()

        conn.execute(
            """
            INSERT INTO topic_claims
                (topic_id, claim_text, claim_type, object_name, actor, status,
                 confidence, evidence_level, verdict_summary, missing_coverage_json,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(topic_id) DO UPDATE SET
                claim_text = excluded.claim_text,
                claim_type = excluded.claim_type,
                object_name = excluded.object_name,
                actor = excluded.actor,
                status = excluded.status,
                confidence = excluded.confidence,
                evidence_level = excluded.evidence_level,
                verdict_summary = excluded.verdict_summary,
                missing_coverage_json = excluded.missing_coverage_json,
                updated_at = excluded.updated_at
            """,
            (
                topic_id,
                claim_text,
                claim_type,
                topic.get("entity") or topic.get("title"),
                topic.get("entity") or "source coverage",
                status,
                confidence,
                evidence_level,
                summary,
                json.dumps(missing, ensure_ascii=True),
                now,
                now,
            ),
        )
        conn.commit()
        return {
            "topic_id": topic_id,
            "updated": True,
            "status": status,
            "confidence": confidence,
            "evidence_level": evidence_level,
            "missing": missing,
        }
    except Exception:
        conn.rollback()
        logger.exception("Claim refresh failed for topic %s", topic_id)
        raise
    finally:
        conn.close()


def refresh_claims(updated_only: bool = True) -> dict[str, Any]:
    conn = _get_db()
    try:
        if updated_only:
            rows = conn.execute(
                """
                SELECT t.id
                FROM topics t
                LEFT JOIN topic_claims tc ON tc.topic_id = t.id
                WHERE t.status = 'active'
                  AND (tc.id IS NULL OR t.last_updated_at > tc.updated_at)
                """
            ).fetchall()
        else:
            rows = conn.execute("SELECT id FROM topics WHERE status = 'active'").fetchall()
        topic_ids = [r["id"] for r in rows]
    finally:
        conn.close()

    refreshed = 0
    statuses: Counter[str] = Counter()
    for topic_id in topic_ids:
        result = refresh_claim_for_topic(topic_id)
        if result.get("updated"):
            refreshed += 1
            statuses[result.get("status", "unknown")] += 1

    return {
        "topics_considered": len(topic_ids),
        "claims_refreshed": refreshed,
        "statuses": dict(statuses),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(refresh_claims(updated_only=False), indent=2))

