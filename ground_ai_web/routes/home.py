from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from ground_ai.career import bootstrap_default_career
from ground_ai_web.db import get_db
from ground_ai_web.queries import enrich_claim_topics, get_topics_with_tier_counts, TIER_COLORS, TIER_NAMES

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    with get_db() as db:
        claims_to_check = db.execute(
            """
            SELECT t.*,
                   tc.claim_text,
                   tc.status AS claim_status,
                   tc.confidence AS claim_confidence,
                   tc.evidence_level,
                   tc.verdict_summary,
                   tc.missing_coverage_json,
                   (
                SELECT COUNT(*) FROM topic_items ti
                LEFT JOIN coverage_items ci ON ti.coverage_item_id = ci.id
                LEFT JOIN prediction_sources ps ON ti.coverage_item_id IS NULL AND ti.item_id = ps.id
                WHERE ti.topic_id = t.id
                  AND COALESCE(ci.ingested_at, ps.fetched_at) > datetime('now', '-48 hours')
                   ) as recent_count,
                   (
                SELECT COUNT(*) FROM topic_items ti
                WHERE ti.topic_id = t.id
                  AND ti.evidence_strength IN ('moderate', 'strong')
                   ) as evidence_item_count
            FROM topics t
            LEFT JOIN topic_claims tc ON tc.topic_id = t.id
            WHERE t.status = 'active'
            ORDER BY
                CASE WHEN tc.claim_text IS NULL THEN 1 ELSE 0 END,
                recent_count DESC,
                evidence_item_count DESC,
                COALESCE(tc.confidence, 0) DESC,
                t.last_updated_at DESC
            LIMIT 8
            """
        ).fetchall()

        evidence_gaps = db.execute(
            """
            SELECT t.*,
                   tc.claim_text,
                   tc.status AS claim_status,
                   tc.confidence AS claim_confidence,
                   tc.evidence_level,
                   tc.verdict_summary,
                   tc.missing_coverage_json
            FROM topics t
            LEFT JOIN topic_claims tc ON tc.topic_id = t.id
            WHERE t.status = 'active'
              AND (
                tc.evidence_level IN ('none', 'weak')
                OR (tc.missing_coverage_json IS NOT NULL
                    AND tc.missing_coverage_json != ''
                    AND tc.missing_coverage_json != '[]')
                OR t.item_count < 5
              )
            ORDER BY t.item_count DESC, COALESCE(tc.confidence, 0) DESC, t.last_updated_at DESC
            LIMIT 6
            """
        ).fetchall()

        all_topics = list(claims_to_check) + list(evidence_gaps)
        topic_ids = list({t["id"] for t in all_topics})
        tier_counts_map = get_topics_with_tier_counts(db, topic_ids)

    try:
        career = bootstrap_default_career()
    except Exception:
        career = {"profile": None, "recommendations": [], "plan": None}

    return templates.TemplateResponse(request, "home.html", context={
        "claims_to_check": enrich_claim_topics(claims_to_check, tier_counts_map),
        "evidence_gaps": enrich_claim_topics(evidence_gaps, tier_counts_map),
        "career": career,
        "tier_colors": TIER_COLORS,
        "tier_names": TIER_NAMES,
    })
