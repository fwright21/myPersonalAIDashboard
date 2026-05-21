from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
import json
from pathlib import Path

from ground_ai_web.db import get_db
from ground_ai_web.queries import get_topic_aggregation, TIER_COLORS, TIER_NAMES

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


@router.get("/topic/{slug}", response_class=HTMLResponse)
async def topic_page(request: Request, slug: str):
    with get_db() as db:
        topic = db.execute(
            "SELECT * FROM topics WHERE slug = ? AND status = 'active'", (slug,)
        ).fetchone()
        if not topic:
            raise HTTPException(status_code=404, detail="Topic not found")

        aggregation = get_topic_aggregation(db, topic["id"])

        claim_row = db.execute(
            "SELECT * FROM topic_claims WHERE topic_id = ?",
            (topic["id"],),
        ).fetchone()
        claim = dict(claim_row) if claim_row else None
        if claim:
            try:
                claim["missing_coverage"] = json.loads(claim.get("missing_coverage_json") or "[]")
            except json.JSONDecodeError:
                claim["missing_coverage"] = []

        predictions = db.execute(
            """
            SELECT * FROM predictions
            WHERE topic_id = ?
            ORDER BY made_at DESC
            LIMIT 5
            """,
            (topic["id"],),
        ).fetchall()

    return templates.TemplateResponse(request, "topic.html", context={
        "topic": dict(topic),
        "claim": claim,
        "aggregation": aggregation,
        "predictions": [dict(p) for p in predictions],
        "tier_colors": TIER_COLORS,
        "tier_names": TIER_NAMES,
    })
