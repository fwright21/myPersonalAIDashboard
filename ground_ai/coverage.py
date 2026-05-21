"""Coverage item backfill for Ground AI."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

from ground_ai.sources import normalize_source

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "aibriefing.db"
STOPWORDS = {
    "the", "and", "for", "with", "from", "this", "that", "into", "about",
    "updates", "update", "path", "news", "release", "released", "agents",
    "agent", "model", "models", "ai", "new"
}


def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _canonical_url(url: str | None) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        host = parsed.netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        return urlunparse((parsed.scheme.lower() or "https", host, parsed.path.rstrip("/"), "", "", ""))
    except Exception:
        return (url or "").strip()


def _content_hash(title: str, url: str | None) -> str:
    key = f"{(title or '').strip().lower()}|{_canonical_url(url)}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _cutoff(days: int | None) -> str | None:
    if days is None:
        return None
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def _insert_alias(conn: sqlite3.Connection, normalized: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO source_aliases (alias, source_key, confidence, for_human_review)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(alias) DO UPDATE SET
            source_key = excluded.source_key,
            confidence = excluded.confidence,
            for_human_review = excluded.for_human_review
        """,
        (
            normalized["alias"],
            normalized["source_key"],
            normalized["confidence"],
            1 if normalized["for_human_review"] else 0,
        ),
    )


def _insert_coverage_item(
    conn: sqlite3.Connection,
    *,
    origin_table: str,
    origin_id: int,
    source_name: str | None,
    source_type: str | None,
    title: str,
    summary: str | None,
    url: str | None,
    published_at: str | None,
    ingested_at: str | None,
    score: float | None,
    raw_metadata: dict[str, Any],
) -> int:
    normalized = normalize_source({
        "source_name": source_name,
        "source_type": source_type,
        "url": url,
        "title": title,
    })
    _insert_alias(conn, normalized)

    content_hash = _content_hash(title, url)
    cursor = conn.execute(
        """
        INSERT INTO coverage_items
            (origin_table, origin_id, source_key, source_type, title, summary, url,
             published_at, ingested_at, score, raw_metadata, content_hash, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP), ?, ?, ?, 'active')
        ON CONFLICT(origin_table, origin_id) DO UPDATE SET
            source_key = excluded.source_key,
            source_type = excluded.source_type,
            title = excluded.title,
            summary = excluded.summary,
            url = excluded.url,
            published_at = excluded.published_at,
            ingested_at = excluded.ingested_at,
            score = excluded.score,
            raw_metadata = excluded.raw_metadata,
            content_hash = excluded.content_hash
        """,
        (
            origin_table,
            origin_id,
            normalized["source_key"],
            normalized["source_type"],
            title or "Untitled",
            summary,
            url,
            published_at,
            ingested_at,
            score,
            json.dumps(raw_metadata, ensure_ascii=True),
            content_hash,
        ),
    )
    return cursor.rowcount


def _mark_duplicates(conn: sqlite3.Connection) -> None:
    conn.execute("UPDATE coverage_items SET status = 'active' WHERE status = 'duplicate'")
    conn.execute(
        """
        UPDATE coverage_items
        SET status = 'duplicate'
        WHERE id NOT IN (
            SELECT MIN(id) FROM coverage_items GROUP BY content_hash
        )
        """
    )


def backfill_coverage_items(days: int | None = None) -> dict[str, Any]:
    """
    Backfill coverage_items from raw_sources and prediction_sources.

    Idempotent and safe to rerun. When days is provided, only recently ingested
    source rows are refreshed, but duplicate marking is global.
    """
    cutoff = _cutoff(days)
    result = {
        "raw_sources_seen": 0,
        "prediction_sources_seen": 0,
        "upserts": 0,
        "active_coverage_items": 0,
        "duplicate_coverage_items": 0,
    }

    conn = _get_db()
    try:
        pred_sql = """
            SELECT id, source_name, title, summary, url, published_date, fetched_at
            FROM prediction_sources
        """
        pred_params: list[Any] = []
        if cutoff:
            pred_sql += " WHERE fetched_at >= ?"
            pred_params.append(cutoff)

        for row in conn.execute(pred_sql, pred_params).fetchall():
            result["prediction_sources_seen"] += 1
            result["upserts"] += _insert_coverage_item(
                conn,
                origin_table="prediction_sources",
                origin_id=row["id"],
                source_name=row["source_name"],
                source_type="newsletter",
                title=row["title"],
                summary=row["summary"],
                url=row["url"],
                published_at=row["published_date"],
                ingested_at=row["fetched_at"],
                score=None,
                raw_metadata={"source_name": row["source_name"]},
            )

        raw_sql = """
            SELECT id, date, source_type, title, url, score, created_at
            FROM raw_sources
        """
        raw_params: list[Any] = []
        if cutoff:
            raw_sql += " WHERE created_at >= ?"
            raw_params.append(cutoff)

        for row in conn.execute(raw_sql, raw_params).fetchall():
            result["raw_sources_seen"] += 1
            result["upserts"] += _insert_coverage_item(
                conn,
                origin_table="raw_sources",
                origin_id=row["id"],
                source_name=None,
                source_type=row["source_type"],
                title=row["title"],
                summary=None,
                url=row["url"],
                published_at=row["date"],
                ingested_at=row["created_at"],
                score=row["score"],
                raw_metadata={"source_type": row["source_type"], "date": row["date"]},
            )

        _mark_duplicates(conn)
        conn.commit()

        counts = conn.execute(
            """
            SELECT status, COUNT(*) AS cnt
            FROM coverage_items
            GROUP BY status
            """
        ).fetchall()
        for row in counts:
            result[f"{row['status']}_coverage_items"] = row["cnt"]

        return result
    except Exception:
        conn.rollback()
        logger.exception("Coverage item backfill failed")
        raise
    finally:
        conn.close()


def _topic_tokens(topic: sqlite3.Row) -> list[str]:
    text = f"{topic['title']} {topic['entity'] or ''}".lower()
    raw_tokens = re.findall(r"[a-z0-9][a-z0-9-]{1,}", text)
    tokens = []
    for token in raw_tokens:
        token = token.strip("-")
        if not token or token in STOPWORDS:
            continue
        if len(token) < 3 and not any(ch.isdigit() for ch in token):
            continue
        tokens.append(token)
    # Preserve short model strings as a phrase signal.
    if "gpt" in text and "gpt" not in tokens:
        tokens.append("gpt")
    return list(dict.fromkeys(tokens))


def _coverage_match_score(tokens: list[str], item: sqlite3.Row) -> float:
    if not tokens:
        return 0.0
    haystack = f"{item['title']} {item['summary'] or ''}".lower()
    matches = sum(1 for token in tokens if token in haystack)
    if len(tokens) == 1:
        token = tokens[0]
        if len(token) < 5 and not any(ch.isdigit() for ch in token):
            return 0.0
        return 0.72 if matches else 0.0
    if matches < 2:
        return 0.0
    return matches / len(tokens)


def attach_coverage_to_existing_topics(days: int | None = 30, limit_per_topic: int = 25) -> dict[str, Any]:
    """
    Conservatively attach unassigned coverage_items to existing topics.

    This is not a replacement for clustering. It is a compatibility bridge so
    legacy topics can immediately benefit from the full coverage corpus.
    """
    cutoff = _cutoff(days)
    result = {"topics_seen": 0, "items_attached": 0}
    conn = _get_db()
    try:
        topics = conn.execute(
            "SELECT id, title, entity FROM topics WHERE status = 'active'"
        ).fetchall()
        if cutoff:
            items = conn.execute(
                """
                SELECT id, title, summary, source_key, ingested_at
                FROM coverage_items
                WHERE status = 'active' AND ingested_at >= ?
                  AND id NOT IN (
                    SELECT coverage_item_id FROM topic_items
                    WHERE coverage_item_id IS NOT NULL
                  )
                """,
                (cutoff,),
            ).fetchall()
        else:
            items = conn.execute(
                """
                SELECT id, title, summary, source_key, ingested_at
                FROM coverage_items
                WHERE status = 'active'
                  AND id NOT IN (
                    SELECT coverage_item_id FROM topic_items
                    WHERE coverage_item_id IS NOT NULL
                  )
                """
            ).fetchall()

        now = datetime.now(timezone.utc).isoformat()
        for topic in topics:
            result["topics_seen"] += 1
            tokens = _topic_tokens(topic)
            if not tokens:
                continue
            ranked = []
            for item in items:
                score = _coverage_match_score(tokens, item)
                if score >= 0.5:
                    ranked.append((score, item["id"]))
            ranked.sort(reverse=True)
            for score, item_id in ranked[:limit_per_topic]:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO topic_items
                        (topic_id, coverage_item_id, relevance_score, classified_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (topic["id"], item_id, round(score, 4), now),
                )
                result["items_attached"] += conn.execute("SELECT changes()").fetchone()[0]

            count = conn.execute(
                "SELECT COUNT(*) FROM topic_items WHERE topic_id = ?",
                (topic["id"],),
            ).fetchone()[0]
            conn.execute(
                "UPDATE topics SET item_count = ?, last_updated_at = ? WHERE id = ?",
                (count, now, topic["id"]),
            )

        conn.commit()
        return result
    except Exception:
        conn.rollback()
        logger.exception("Coverage assignment failed")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    result = backfill_coverage_items()
    result["assignment"] = attach_coverage_to_existing_topics()
    print(json.dumps(result, indent=2))
