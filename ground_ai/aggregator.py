# Ground AI Phase 4: Per-topic aggregation engine.
import json
import logging
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from ground_ai.tiers import get_tier

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "aibriefing.db"


# ---------------------------------------------------------------------------
# DB helper
# ---------------------------------------------------------------------------

def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _ensure_state_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ground_ai_state (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    conn.commit()


# ---------------------------------------------------------------------------
# Data fetching
# ---------------------------------------------------------------------------

def _get_topic_items(topic_id: int, conn: sqlite3.Connection) -> List[dict]:
    """
    Fetch all topic_items joined with coverage_items, falling back to legacy
    prediction_sources rows for pre-Phase-6 topic assignments.
    Returns list of dicts with: item_id, source_name, tier, classification,
    sentiment, relevance_score, published_at.
    """
    rows = conn.execute("""
        SELECT
            ti.item_id,
            ti.classification,
            ti.sentiment,
            ti.relevance_score,
            ti.excerpt,
            COALESCE(ci.source_key, ps.source_name) AS source_name,
            COALESCE(ci.source_type, 'newsletter') AS source_type,
            COALESCE(ci.title, ps.title) AS title,
            COALESCE(ci.url, ps.url) AS url,
            COALESCE(ci.published_at, ps.published_date) AS published_at,
            ti.item_role,
            ti.stance,
            ti.evidence_strength,
            ti.source_class,
            ti.claim_relevance
        FROM topic_items ti
        LEFT JOIN coverage_items ci ON ti.coverage_item_id = ci.id
        LEFT JOIN prediction_sources ps ON ti.coverage_item_id IS NULL AND ti.item_id = ps.id
        WHERE ti.topic_id = ?
        ORDER BY ti.relevance_score DESC
    """, (topic_id,)).fetchall()

    items = []
    for row in rows:
        d = dict(row)
        d["tier"] = get_tier(d["source_name"])  # None if unknown source
        items.append(d)
    return items


def _group_by_tier(items: List[dict]) -> Dict[int, List[dict]]:
    groups: Dict[int, List[dict]] = {}
    for item in items:
        tier = item.get("tier")
        if tier is not None:
            groups.setdefault(tier, []).append(item)
    return groups


# ---------------------------------------------------------------------------
# Score computation
# ---------------------------------------------------------------------------

def _sentiment_ratio(items: List[dict]) -> float:
    """
    Returns a score in [0, 1] where 0 = all negative, 0.5 = neutral/mixed, 1 = all positive.
    """
    if not items:
        return 0.5
    pos = sum(1 for i in items if i.get("sentiment") == "positive")
    neg = sum(1 for i in items if i.get("sentiment") == "negative")
    total = len(items)
    # Rescale from [-1, 1] to [0, 1]
    raw = (pos - neg) / total
    return (raw + 1) / 2


def compute_hype_score(items: List[dict], by_tier: Dict[int, List[dict]]) -> Optional[float]:
    """
    Measures uncritical enthusiasm from high-distribution, low-verification sources.
    Returns 0–10, or None if no Tier 7 items.
    """
    total = len(items)
    if total == 0:
        return None

    tier7 = by_tier.get(7, [])
    if not tier7:
        return 0.0

    volume_weight = (len(tier7) / total) * 0.5
    positive_ratio_t7 = sum(1 for i in tier7 if i.get("sentiment") == "positive") / len(tier7)
    hype_classification_ratio = sum(1 for i in items if i.get("classification") == "hype") / total

    raw = volume_weight + positive_ratio_t7 * 0.3 + hype_classification_ratio * 0.2
    return min(round(raw * 10, 2), 10.0)


def compute_practitioner_score(items: List[dict], by_tier: Dict[int, List[dict]]) -> Optional[float]:
    """
    Measures community practitioner sentiment (Tier 6 + Tier 4).
    Returns 0–10, or None if insufficient data.
    """
    tier6 = by_tier.get(6, [])
    tier4 = by_tier.get(4, [])

    if not tier6 and not tier4:
        return None

    review_ratio = sum(1 for i in items if i.get("classification") == "review") / max(len(items), 1)

    if tier6 and tier4:
        score = _sentiment_ratio(tier6) * 0.6 + _sentiment_ratio(tier4) * 0.3 + review_ratio * 0.1
    elif tier6:
        score = _sentiment_ratio(tier6) * 0.9 + review_ratio * 0.1
    else:
        score = _sentiment_ratio(tier4) * 0.9 + review_ratio * 0.1

    return round(score * 10, 2)


def compute_benchmark_score(items: List[dict], by_tier: Dict[int, List[dict]]) -> Optional[float]:
    """
    Objective performance proxy: presence of Tier 2 (benchmark) coverage.
    v1: 0–10 based on tier 2 item count (numerical extraction deferred to v2).
    """
    tier2 = by_tier.get(2, [])
    if not tier2:
        return None
    return round(min(len(tier2), 5) / 5 * 10, 2)


def detect_blindspots(by_tier: Dict[int, List[dict]], total: int) -> List[str]:
    if total < 5:
        return []

    blindspots = []

    if len(by_tier.get(1, [])) >= 3 and not by_tier.get(2):
        blindspots.append("No benchmark coverage despite primary source activity")

    tier7_count = len(by_tier.get(7, []))
    tier6_count = len(by_tier.get(6, []))
    if tier7_count > tier6_count * 3 and tier7_count >= 5:
        blindspots.append("Heavy social coverage but weak practitioner signal")

    if total > 20 and not by_tier.get(8):
        blindspots.append("No policy or safety coverage")

    return blindspots


# ---------------------------------------------------------------------------
# Per-tier summary
# ---------------------------------------------------------------------------

def _summarise_tier(items: List[dict]) -> dict:
    sentiment_counts = Counter(i.get("sentiment") or "neutral" for i in items)
    return {
        "count": len(items),
        "sentiment_breakdown": {
            "positive": sentiment_counts["positive"],
            "negative": sentiment_counts["negative"],
            "mixed": sentiment_counts["mixed"],
            "neutral": sentiment_counts["neutral"],
        },
        "top_items": items[:5],  # already sorted by relevance_score DESC
        "classification_counts": dict(Counter(
            i.get("classification") or "neutral" for i in items
        )),
    }


# ---------------------------------------------------------------------------
# Core aggregation
# ---------------------------------------------------------------------------

def aggregate_topic(topic_id: int) -> dict:
    """
    Compute full aggregation for one topic. Writes scores back to topics table.
    Returns the full aggregation dict (used directly by webfront queries).
    """
    conn = _get_db()
    try:
        items = _get_topic_items(topic_id, conn)
        by_tier = _group_by_tier(items)
        total = len(items)

        hype_score = compute_hype_score(items, by_tier)
        practitioner_score = compute_practitioner_score(items, by_tier)
        benchmark_score = compute_benchmark_score(items, by_tier)
        hype_gap = None
        if hype_score is not None and practitioner_score is not None:
            hype_gap = round(hype_score - practitioner_score, 2)

        blindspots = detect_blindspots(by_tier, total)

        now = datetime.now(timezone.utc).isoformat()
        conn.execute("""
            UPDATE topics SET
                hype_score = ?,
                practitioner_score = ?,
                benchmark_score = ?,
                hype_gap = ?,
                last_updated_at = ?
            WHERE id = ?
        """, (hype_score, practitioner_score, benchmark_score, hype_gap, now, topic_id))
        conn.commit()

        return {
            "topic_id": topic_id,
            "by_tier": {t: _summarise_tier(i) for t, i in by_tier.items()},
            "hype_score": hype_score,
            "practitioner_score": practitioner_score,
            "benchmark_score": benchmark_score,
            "hype_gap": hype_gap,
            "blindspots": blindspots,
            "total_items": total,
            "unrated_count": sum(1 for i in items if i.get("tier") is None),
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Refresh orchestration
# ---------------------------------------------------------------------------

def _last_refresh_ts(conn: sqlite3.Connection) -> Optional[str]:
    _ensure_state_table(conn)
    row = conn.execute(
        "SELECT value FROM ground_ai_state WHERE key = 'last_aggregation_refresh'"
    ).fetchone()
    return row["value"] if row else None


def _save_refresh_ts(conn: sqlite3.Connection) -> None:
    now = datetime.now(timezone.utc).isoformat()
    conn.execute("""
        INSERT INTO ground_ai_state (key, value) VALUES ('last_aggregation_refresh', ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
    """, (now,))
    conn.commit()


def refresh_aggregations(updated_only: bool = True) -> dict:
    """
    Recompute scores for all active topics, or only those updated since last refresh.
    Called from briefing.py after detect_topics_from_recent_items().
    Returns: {topics_refreshed: int}
    """
    conn = _get_db()
    try:
        _ensure_state_table(conn)

        if updated_only:
            last_ts = _last_refresh_ts(conn)
            if last_ts:
                rows = conn.execute("""
                    SELECT id FROM topics
                    WHERE status = 'active' AND last_updated_at > ?
                """, (last_ts,)).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id FROM topics WHERE status = 'active'"
                ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id FROM topics WHERE status = 'active'"
            ).fetchall()

        topic_ids = [r["id"] for r in rows]
        _save_refresh_ts(conn)
    finally:
        conn.close()

    refreshed = 0
    for topic_id in topic_ids:
        try:
            aggregate_topic(topic_id)
            refreshed += 1
        except Exception as e:
            logger.error(f"Aggregation failed for topic {topic_id}: {e}", exc_info=True)

    logger.info(f"Ground AI aggregations refreshed: {refreshed}/{len(topic_ids)}")
    return {"topics_refreshed": refreshed}
