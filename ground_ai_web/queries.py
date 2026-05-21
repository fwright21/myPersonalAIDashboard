"""Read-only query helpers for Ground AI web front."""
import json
import sqlite3
from collections import Counter

from ground_ai.tiers import get_source_tier


TIER_NAMES = {
    0: "Unrated",
    1: "Primary Research",
    2: "Benchmarks",
    3: "Journalism",
    4: "Newsletters",
    5: "Podcasts",
    6: "Community",
    7: "Social / Influencer",
    8: "Policy / Safety",
}

TIER_COLORS = {
    0: "#94a3b8",
    1: "#2563eb",
    2: "#0891b2",
    3: "#0f766e",
    4: "#64748b",
    5: "#a16207",
    6: "#16a34a",
    7: "#ea580c",
    8: "#475569",
}

STATUS_LABELS = {
    "supported": "Supported",
    "promising": "Promising",
    "early": "Early",
    "overhyped": "Overhyped",
    "contradicted": "Contradicted",
    "mixed": "Mixed",
    "unknown": "Unknown",
}


def _decode_json_list(raw: str | None) -> list:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def enrich_claim_topics(rows, tier_counts_map: dict[int, dict] | None = None) -> list[dict]:
    """Attach normalized claim fields used by cards and lists."""
    tier_counts_map = tier_counts_map or {}
    result = []
    for row in rows:
        topic = dict(row)
        topic["tier_counts"] = tier_counts_map.get(topic["id"], {})
        topic["claim_text"] = topic.get("claim_text") or topic.get("title") or "Untitled claim"
        topic["claim_status"] = topic.get("claim_status") or "unknown"
        topic["claim_status_label"] = STATUS_LABELS.get(topic["claim_status"], topic["claim_status"].replace("_", " ").title())
        topic["claim_confidence"] = float(topic.get("claim_confidence") or 0.0)
        topic["evidence_level"] = topic.get("evidence_level") or "none"
        topic["verdict_summary"] = topic.get("verdict_summary") or topic.get("description") or ""
        topic["missing_coverage"] = _decode_json_list(topic.get("missing_coverage_json"))
        result.append(topic)
    return result


def _detect_blindspots(by_tier: dict) -> list[str]:
    total = sum(d["count"] for d in by_tier.values())
    if total < 5:
        return []
    blindspots = []
    t1 = by_tier.get(1, {}).get("count", 0)
    t2 = by_tier.get(2, {}).get("count", 0)
    t6 = by_tier.get(6, {}).get("count", 0)
    t7 = by_tier.get(7, {}).get("count", 0)
    t8 = by_tier.get(8, {}).get("count", 0)
    if t1 >= 3 and t2 == 0:
        blindspots.append("No benchmark coverage despite primary source activity")
    if t7 > t6 * 3:
        blindspots.append("Heavy social coverage but weak practitioner signal")
    if total > 20 and t8 == 0:
        blindspots.append("No policy or safety coverage")
    return blindspots


def get_topic_aggregation(db: sqlite3.Connection, topic_id: int) -> dict:
    """
    Build per-tier aggregation for a topic from topic_items + coverage_items,
    falling back to legacy prediction_sources rows where needed.
    Falls back gracefully if aggregator (Phase 4) hasn't run yet.
    """
    rows = db.execute(
        """
        SELECT
               ti.relevance_score, ti.classification, ti.sentiment, ti.excerpt,
               ti.item_role, ti.stance, ti.evidence_strength, ti.source_class,
               COALESCE(ci.id, ps.id) as item_id,
               ci.id as coverage_item_id,
               COALESCE(ci.source_key, ps.source_name) as source_name,
               COALESCE(ci.source_type, 'newsletter') as source_type,
               COALESCE(ci.title, ps.title) as title,
               COALESCE(ci.url, ps.url) as url
        FROM topic_items ti
        LEFT JOIN coverage_items ci ON ti.coverage_item_id = ci.id
        LEFT JOIN prediction_sources ps ON ti.coverage_item_id IS NULL AND ti.item_id = ps.id
        WHERE ti.topic_id = ?
        ORDER BY ti.relevance_score DESC
        """,
        (topic_id,),
    ).fetchall()

    by_tier: dict[int, dict] = {}
    role_counts: Counter = Counter()
    stance_counts: Counter = Counter()
    evidence_counts: Counter = Counter()

    for row in rows:
        source_rating = get_source_tier(row["source_name"])
        tier = source_rating.get("tier") if source_rating else 0

        if tier not in by_tier:
            by_tier[tier] = {
                "count": 0,
                "sentiment_breakdown": {"positive": 0, "negative": 0, "mixed": 0, "neutral": 0},
                "top_items": [],
                "classification_counts": Counter(),
            }

        td = by_tier[tier]
        td["count"] += 1

        sent = row["sentiment"] or "neutral"
        if sent in td["sentiment_breakdown"]:
            td["sentiment_breakdown"][sent] += 1

        if row["classification"]:
            td["classification_counts"][row["classification"]] += 1
        if row["item_role"]:
            role_counts[row["item_role"]] += 1
        if row["stance"]:
            stance_counts[row["stance"]] += 1
        if row["evidence_strength"]:
            evidence_counts[row["evidence_strength"]] += 1

        td["top_items"].append({
            "item_id": row["item_id"],
            "source_name": row["source_name"],
            "source_type": row["source_type"],
            "display_name": source_rating.get("display_name") if source_rating else row["source_name"],
            "coverage_item_id": row["coverage_item_id"],
            "title": row["title"],
            "url": row["url"] or "",
            "classification": row["classification"],
            "sentiment": row["sentiment"],
            "excerpt": row["excerpt"],
            "relevance_score": row["relevance_score"],
            "item_role": row["item_role"],
            "stance": row["stance"],
            "evidence_strength": row["evidence_strength"],
            "source_class": row["source_class"] or row["source_type"],
        })

    # Limit top_items to highest relevance
    for td in by_tier.values():
        td["top_items"] = sorted(td["top_items"], key=lambda x: x["relevance_score"], reverse=True)

    # Tier counts for mini coverage bar
    tier_counts = {t: d["count"] for t, d in by_tier.items()}

    blindspots = _detect_blindspots(by_tier)

    return {
        "by_tier": by_tier,
        "tier_counts": tier_counts,
        "blindspots": blindspots,
        "role_counts": dict(role_counts),
        "stance_counts": dict(stance_counts),
        "evidence_counts": dict(evidence_counts),
    }


def get_topics_with_tier_counts(db: sqlite3.Connection, topic_ids: list[int]) -> dict[int, dict]:
    """Return {topic_id: tier_counts} for a batch of topics (used in home/browse cards)."""
    if not topic_ids:
        return {}
    placeholders = ",".join("?" * len(topic_ids))
    rows = db.execute(
        f"""
        SELECT
            ti.topic_id,
            COALESCE(ci.source_key, ps.source_name) AS source_name,
            COUNT(*) as cnt
        FROM topic_items ti
        LEFT JOIN coverage_items ci ON ti.coverage_item_id = ci.id
        LEFT JOIN prediction_sources ps ON ti.coverage_item_id IS NULL AND ti.item_id = ps.id
        WHERE ti.topic_id IN ({placeholders})
        GROUP BY ti.topic_id, source_name
        """,
        topic_ids,
    ).fetchall()

    result: dict[int, dict] = {tid: {} for tid in topic_ids}
    for row in rows:
        source_rating = get_source_tier(row["source_name"])
        tier = source_rating.get("tier") if source_rating else 0
        tid = row["topic_id"]
        result[tid][tier] = result[tid].get(tier, 0) + row["cnt"]

    return result
