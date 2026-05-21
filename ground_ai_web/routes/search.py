from fastapi import APIRouter, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from ground_ai_web.db import get_db
from ground_ai_web.queries import enrich_claim_topics, get_topics_with_tier_counts, TIER_COLORS, TIER_NAMES

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


@router.get("/search", response_class=HTMLResponse)
async def search(request: Request, q: str = Query(default="")):
    results = []
    if q.strip():
        pattern = f"%{q.strip()}%"
        with get_db() as db:
            rows = db.execute(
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
                    t.title LIKE ?
                    OR t.description LIKE ?
                    OR t.entity LIKE ?
                    OR tc.claim_text LIKE ?
                    OR tc.verdict_summary LIKE ?
                  )
                ORDER BY item_count DESC
                LIMIT 30
                """,
                (pattern, pattern, pattern, pattern, pattern),
            ).fetchall()
            topic_ids = [r["id"] for r in rows]
            tier_counts_map = get_topics_with_tier_counts(db, topic_ids)

        results = enrich_claim_topics(rows, tier_counts_map)

    return templates.TemplateResponse(request, "search.html", context={
        "q": q,
        "results": results,
        "tier_colors": TIER_COLORS,
        "tier_names": TIER_NAMES,
    })
