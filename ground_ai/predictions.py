# Ground AI Phase 4: Prediction extraction (v1 — LLM extract, manual verify).
import json
import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from ground_ai.tiers import get_tier

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "aibriefing.db"

# Only extract predictions from sources credible enough to make attributable claims.
PREDICTION_TIERS = {1, 2, 3, 4, 5}

PREDICTION_EXTRACTION_PROMPT = """Extract specific verifiable predictions from this AI content.

A prediction = a statement of the form "X will Y [by/within Z]" or "X cannot/will not Y".
Only extract predictions that are:
1. Specific (not vague aspirations like "AI will change everything")
2. About AI capabilities, timelines, or real-world impact
3. Attributable to the author of the content (not quotes from others)

Content:
{text}

Source: {source_name} (Tier {tier})

Return a JSON array only (no markdown, no explanation). Empty array if no predictions found.
[
  {{
    "text": "verbatim or close paraphrase of the prediction",
    "claim_type": "capability|timeline|impact|displacement",
    "verifiability": "verifiable|partially|unverifiable"
  }}
]"""


def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _get_groq_client():
    load_dotenv(Path(__file__).parent.parent / ".env")
    from groq import Groq
    return Groq(api_key=os.getenv("GROQ_API_KEY"))


def extract_predictions_from_item(
    item: dict,
    topic_id: int,
    groq_client=None,
) -> list[dict]:
    """
    LLM-extract verifiable predictions from a single item.
    Only runs for Tier 1–5 items. Returns list of prediction dicts ready for DB insert.
    """
    tier = get_tier(item.get("source_name", ""))
    if tier is None or tier not in PREDICTION_TIERS:
        return []

    text = item.get("content") or item.get("title") or ""
    if len(text) < 50:
        return []

    if groq_client is None:
        groq_client = _get_groq_client()

    prompt = PREDICTION_EXTRACTION_PROMPT.format(
        text=text[:3000],  # cap to avoid token waste
        source_name=item.get("source_name", "unknown"),
        tier=tier,
    )

    try:
        resp = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=512,
        )
        raw = resp.choices[0].message.content.strip()
        predictions = json.loads(raw)
        if not isinstance(predictions, list):
            return []
    except (json.JSONDecodeError, Exception) as e:
        logger.debug(f"Prediction extraction failed for item {item.get('id')}: {e}")
        return []

    now = datetime.now(timezone.utc).isoformat()
    made_at = item.get("published_at") or now

    return [
        {
            "topic_id": topic_id,
            "item_id": item.get("id"),
            "text": p.get("text", "")[:500],
            "claim_type": p.get("claim_type"),
            "verifiability": p.get("verifiability"),
            "made_at": made_at,
            "outcome": "pending",
        }
        for p in predictions
        if p.get("text")
    ]


def save_predictions(predictions: list[dict], conn: sqlite3.Connection) -> int:
    """Insert predictions, skip duplicates (same topic_id + item_id + text prefix)."""
    inserted = 0
    for p in predictions:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO predictions
                    (topic_id, item_id, text, claim_type, verifiability, made_at, outcome)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                p["topic_id"], p["item_id"], p["text"],
                p.get("claim_type"), p.get("verifiability"),
                p["made_at"], p.get("outcome", "pending"),
            ))
            inserted += conn.execute("SELECT changes()").fetchone()[0]
        except sqlite3.Error as e:
            logger.warning(f"Failed to insert prediction: {e}")
    conn.commit()
    return inserted


def extract_predictions_for_topic(topic_id: int) -> dict:
    """
    Extract predictions from all Tier 1–5 items for a topic that don't have predictions yet.
    Returns {extracted: int, items_processed: int}
    """
    conn = _get_db()
    try:
        rows = conn.execute("""
            SELECT ps.id, ps.source_name, ps.title, ps.summary AS content, ps.published_date AS published_at
            FROM topic_items ti
            JOIN prediction_sources ps ON ti.item_id = ps.id
            WHERE ti.topic_id = ?
            AND NOT EXISTS (
                SELECT 1 FROM predictions p
                WHERE p.topic_id = ti.topic_id AND p.item_id = ti.item_id
            )
        """, (topic_id,)).fetchall()
    finally:
        conn.close()

    if not rows:
        return {"extracted": 0, "items_processed": 0}

    groq_client = _get_groq_client()
    total_extracted = 0
    processed = 0

    conn = _get_db()
    try:
        for row in rows:
            item = dict(row)
            preds = extract_predictions_from_item(item, topic_id, groq_client)
            if preds:
                total_extracted += save_predictions(preds, conn)
            processed += 1
    finally:
        conn.close()

    return {"extracted": total_extracted, "items_processed": processed}
