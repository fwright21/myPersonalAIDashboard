from fastapi import APIRouter, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from ground_ai_web.db import get_db
from ground_ai_web.queries import enrich_claim_topics, get_topics_with_tier_counts, TIER_COLORS, TIER_NAMES

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))

VALID_SORTS = {"recent", "confidence", "evidence", "item_count", "hype_gap"}
VALID_CATEGORIES = {
    "model_release", "tool", "paper", "claim", "announcement", "benchmark", "other"
}


@router.get("/browse", response_class=HTMLResponse)
async def browse(
    request: Request,
    category: str = Query(default="", alias="category"),
    sort: str = Query(default="recent"),
    page: int = Query(default=1, ge=1),
):
    if sort not in VALID_SORTS:
        sort = "recent"
    if category and category not in VALID_CATEGORIES:
        category = ""

    per_page = 18
    offset = (page - 1) * per_page

    sort_sql = {
        "recent": "t.last_updated_at DESC",
        "confidence": "COALESCE(tc.confidence, 0) DESC, t.item_count DESC",
        "evidence": """
            CASE COALESCE(tc.evidence_level, 'none')
                WHEN 'strong' THEN 5
                WHEN 'moderate' THEN 4
                WHEN 'weak' THEN 3
                WHEN 'none' THEN 2
                ELSE 1
            END DESC,
            COALESCE(tc.confidence, 0) DESC
        """,
        "item_count": "t.item_count DESC",
        "hype_gap": "ABS(COALESCE(t.hype_gap, 0)) DESC",
    }[sort]

    where_clauses = ["t.status = 'active'"]
    params: list = []
    if category:
        where_clauses.append("t.category = ?")
        params.append(category)

    where_sql = " AND ".join(where_clauses)

    with get_db() as db:
        total = db.execute(
            f"SELECT COUNT(*) FROM topics t WHERE {where_sql}", params
        ).fetchone()[0]

        topics = db.execute(
            f"""
            SELECT t.*,
                   tc.claim_text,
                   tc.status AS claim_status,
                   tc.confidence AS claim_confidence,
                   tc.evidence_level,
                   tc.verdict_summary,
                   tc.missing_coverage_json
            FROM topics t
            LEFT JOIN topic_claims tc ON tc.topic_id = t.id
            WHERE {where_sql}
            ORDER BY {sort_sql}
            LIMIT ? OFFSET ?
            """,
            params + [per_page, offset],
        ).fetchall()

        topic_ids = [t["id"] for t in topics]
        tier_counts_map = get_topics_with_tier_counts(db, topic_ids)

    enriched = enrich_claim_topics(topics, tier_counts_map)

    is_htmx = request.headers.get("HX-Request") == "true"
    context = {
        "topics": enriched,
        "category": category,
        "sort": sort,
        "page": page,
        "total": total,
        "per_page": per_page,
        "tier_colors": TIER_COLORS,
        "tier_names": TIER_NAMES,
        "valid_categories": sorted(VALID_CATEGORIES),
    }

    if is_htmx:
        return templates.TemplateResponse(request, "browse_list_partial.html", context=context)
    return templates.TemplateResponse(request, "browse.html", context=context)
