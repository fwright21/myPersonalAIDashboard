from fastapi import APIRouter, HTTPException
from ground_ai_web.db import get_db
from ground_ai_web.queries import get_topic_aggregation
from ground_ai.tiers import load_source_ratings

router = APIRouter()


@router.get("/topic/{slug}")
async def api_topic(slug: str):
    with get_db() as db:
        topic = db.execute(
            "SELECT * FROM topics WHERE slug = ? AND status = 'active'", (slug,)
        ).fetchone()
        if not topic:
            raise HTTPException(status_code=404)
        aggregation = get_topic_aggregation(db, topic["id"])
        claim = db.execute(
            "SELECT * FROM topic_claims WHERE topic_id = ?",
            (topic["id"],),
        ).fetchone()
    return {
        "topic": dict(topic),
        "claim": dict(claim) if claim else None,
        "aggregation": aggregation,
    }


@router.get("/topics")
async def api_topics(limit: int = 50, offset: int = 0):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT t.id, t.slug, t.title, t.category, t.entity, t.item_count,
                   t.hype_score, t.practitioner_score, t.hype_gap, t.first_detected_at, t.last_updated_at,
                   tc.claim_text, tc.status AS claim_status, tc.confidence AS claim_confidence,
                   tc.evidence_level, tc.verdict_summary, tc.missing_coverage_json
            FROM topics t
            LEFT JOIN topic_claims tc ON tc.topic_id = t.id
            WHERE t.status = 'active'
            ORDER BY t.last_updated_at DESC
            LIMIT ? OFFSET ?
            """,
            (min(limit, 200), offset),
        ).fetchall()
    return {"topics": [dict(r) for r in rows]}


@router.get("/sources")
async def api_sources():
    ratings = load_source_ratings()
    return {"sources": list(ratings.values())}
