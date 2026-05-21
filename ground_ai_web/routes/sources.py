from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from ground_ai_web.db import get_db
from ground_ai_web.queries import TIER_COLORS, TIER_NAMES
from ground_ai.tiers import load_source_ratings

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


@router.get("/sources", response_class=HTMLResponse)
async def sources_page(request: Request):
    rated = load_source_ratings()  # {name: rating_dict}

    with get_db() as db:
        item_counts = {
            row["source_key"]: row["cnt"]
            for row in db.execute(
                """
                SELECT source_key, COUNT(*) as cnt
                FROM coverage_items
                WHERE status = 'active'
                GROUP BY source_key
                """
            ).fetchall()
        }
        aliases = {
            row["source_key"]: dict(row)
            for row in db.execute(
                """
                SELECT source_key, alias, confidence, for_human_review
                FROM source_aliases
                """
            ).fetchall()
        }

    # Group by tier
    by_tier: dict[int, list] = {}
    for name, rating in rated.items():
        tier = rating.get("tier", 6)
        by_tier.setdefault(tier, []).append({
            **rating,
            "item_count": item_counts.get(name, 0),
        })

    for name, count in item_counts.items():
        if name in rated:
            continue
        alias = aliases.get(name, {})
        by_tier.setdefault(0, []).append({
            "name": name,
            "display_name": alias.get("alias") or name,
            "factuality_rating": "unrated",
            "hype_tendency": "unrated",
            "item_count": count,
            "for_human_review": alias.get("for_human_review", 1),
        })

    for tier_list in by_tier.values():
        tier_list.sort(key=lambda x: -x["item_count"])

    return templates.TemplateResponse(request, "sources.html", context={
        "by_tier": dict(sorted(by_tier.items())),
        "tier_colors": TIER_COLORS,
        "tier_names": TIER_NAMES,
    })
