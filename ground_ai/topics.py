# Ground AI Phase 3: Topic Detection Pipeline.
import json
import logging
import re
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import numpy as np

from ground_ai.config import (
    CLUSTER_SAMPLE_SIZE,
    HDBSCAN_MIN_CLUSTER_SIZE,
    HDBSCAN_MIN_SAMPLES,
    NOISE_ASSIGNMENT_THRESHOLD,
    TOPIC_DETECTION_DAYS,
    TOPIC_MERGE_THRESHOLD,
)
from ground_ai.prompts import ITEM_CLASSIFICATION_PROMPT, TOPIC_NAMING_PROMPT
from ground_ai.tiers import get_source_tier

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "aibriefing.db"
CHROMA_DB_PATH = str(Path(__file__).parent.parent / ".chroma_db")


# ---------------------------------------------------------------------------
# DB / client helpers
# ---------------------------------------------------------------------------

def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _get_groq_client():
    import os
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent.parent / ".env")
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None
    from groq import Groq
    return Groq(api_key=api_key)


def _get_chroma_collection():
    import chromadb
    client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
    return client.get_or_create_collection(
        name="briefing_items",
        metadata={"hnsw:space": "cosine"},
    )


def _embed_text(text: str) -> Optional[list]:
    """Embed text with Ollama nomic-embed-text."""
    try:
        from ollama import Client
        client = Client(host="http://localhost:11434")
        text_to_embed = (text or "empty")[:1000]
        response = client.embeddings(model="nomic-embed-text", prompt=text_to_embed)
        emb = getattr(response, "embedding", None) or response.get("embedding")
        return emb
    except Exception as e:
        logger.warning(f"Ground AI embed_text failed: {e}")
        return None


# ---------------------------------------------------------------------------
# Data fetching
# ---------------------------------------------------------------------------

def _fetch_unassigned_items(days: int) -> list[dict]:
    """Return coverage_items from last `days` days not yet in topic_items."""
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    conn = _get_db()
    try:
        rows = conn.execute(
            """
            SELECT
                ci.id,
                ci.source_key AS source_name,
                ci.source_key,
                ci.source_type,
                ci.title,
                ci.summary,
                ci.url,
                ci.ingested_at AS fetched_at,
                ci.published_at
            FROM coverage_items ci
            WHERE ci.ingested_at >= ?
              AND ci.status = 'active'
              AND ci.id NOT IN (
                  SELECT coverage_item_id FROM topic_items
                  WHERE coverage_item_id IS NOT NULL
              )
            ORDER BY ci.ingested_at DESC
            """,
            (cutoff,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------

def _get_or_generate_embeddings(items: list[dict]) -> dict[int, list]:
    """Return {item_id: embedding_vector} for all items, generating missing ones."""
    embeddings: dict[int, list] = {}

    # 1. Try Chroma lookup (coverage items stored under "ci_{id}")
    try:
        collection = _get_chroma_collection()
        chroma_ids = [f"ci_{it['id']}" for it in items]
        results = collection.get(ids=chroma_ids, include=["embeddings"])
        for chroma_id, emb in zip(results["ids"], results["embeddings"]):
            if emb is not None:
                item_id = int(chroma_id.split("_")[1])
                embeddings[item_id] = emb
    except Exception as e:
        logger.warning(f"Ground AI: Chroma lookup failed: {e}")

    # 2. Generate embeddings for items not found in Chroma
    missing = [it for it in items if it["id"] not in embeddings]
    new_ids, new_embs, new_docs = [], [], []

    for item in missing:
        text = f"{item['title']} {item.get('summary') or ''}".strip()
        emb = _embed_text(text)
        if emb:
            embeddings[item["id"]] = emb
            new_ids.append(f"ci_{item['id']}")
            new_embs.append(emb)
            new_docs.append(text[:500])

    # 3. Cache newly generated embeddings in Chroma
    if new_ids:
        try:
            collection = _get_chroma_collection()
            collection.upsert(ids=new_ids, embeddings=new_embs, documents=new_docs)
        except Exception as e:
            logger.warning(f"Ground AI: Chroma upsert failed: {e}")

    return embeddings


# ---------------------------------------------------------------------------
# Similarity / clustering
# ---------------------------------------------------------------------------

def _cosine_similarity(a: list, b: list) -> float:
    va, vb = np.array(a, dtype=float), np.array(b, dtype=float)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    return float(np.dot(va, vb) / denom) if denom > 0 else 0.0


def _fallback_cluster(matrix: np.ndarray) -> np.ndarray:
    """AgglomerativeClustering fallback when hdbscan is unavailable."""
    from sklearn.cluster import AgglomerativeClustering
    n_clusters = max(1, len(matrix) // HDBSCAN_MIN_CLUSTER_SIZE)
    return AgglomerativeClustering(
        n_clusters=n_clusters,
        metric="cosine",
        linkage="average",
    ).fit_predict(matrix)


def _cluster(item_ids: list[int], embeddings: dict[int, list]) -> dict[int, list[int]]:
    """Cluster items. Returns {cluster_label: [item_ids]}. Label -1 = noise."""
    ids_with_emb = [iid for iid in item_ids if iid in embeddings]
    if len(ids_with_emb) < HDBSCAN_MIN_CLUSTER_SIZE:
        return {-1: ids_with_emb}

    matrix = np.array([embeddings[iid] for iid in ids_with_emb])

    try:
        import hdbscan
        from sklearn.metrics.pairwise import cosine_distances
        dist_matrix = cosine_distances(matrix)
        labels = hdbscan.HDBSCAN(
            min_cluster_size=HDBSCAN_MIN_CLUSTER_SIZE,
            min_samples=HDBSCAN_MIN_SAMPLES,
            metric="precomputed",
            cluster_selection_method="eom",
        ).fit_predict(dist_matrix)
        # Fall back if HDBSCAN classifies everything as noise (common with small datasets)
        if all(l == -1 for l in labels):
            logger.info("Ground AI: HDBSCAN returned all-noise, using AgglomerativeClustering fallback")
            labels = _fallback_cluster(matrix)
    except ImportError:
        logger.warning("Ground AI: hdbscan not installed, using fallback AgglomerativeClustering")
        labels = _fallback_cluster(matrix)

    clusters: dict[int, list[int]] = {}
    for idx, label in enumerate(labels):
        clusters.setdefault(int(label), []).append(ids_with_emb[idx])
    return clusters


def _sample_representative(item_ids: list[int], embeddings: dict, n: int = CLUSTER_SAMPLE_SIZE) -> list[int]:
    """Return up to n items closest to the cluster centroid."""
    if len(item_ids) <= n:
        return item_ids
    embs = np.array([embeddings[iid] for iid in item_ids if iid in embeddings])
    centroid = embs.mean(axis=0)
    ranked = sorted(
        [(iid, _cosine_similarity(embeddings[iid], centroid.tolist())) for iid in item_ids if iid in embeddings],
        key=lambda x: x[1],
        reverse=True,
    )
    return [iid for iid, _ in ranked[:n]]


# ---------------------------------------------------------------------------
# LLM calls
# ---------------------------------------------------------------------------

def _llm_call(prompt: str, groq_client) -> Optional[str]:
    """Single LLM call with one retry at 2s / 4s backoff."""
    if groq_client is None:
        return None
    for delay in [0, 2, 4]:
        if delay:
            time.sleep(delay)
        try:
            resp = groq_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            logger.warning(f"Ground AI: LLM call failed (delay was {delay}s): {e}")
    return None


def _parse_json_response(raw: Optional[str], context: str) -> Optional[dict]:
    """Strip markdown fences and parse JSON. Returns None on failure."""
    if not raw:
        return None
    cleaned = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`").strip()
    if cleaned.lower() in ("null", "none", ""):
        return None
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        logger.warning(f"Ground AI: malformed JSON ({context}): {cleaned[:120]}")
        return None


def _name_cluster(sample_items: list[dict], groq_client) -> Optional[dict]:
    """Ask LLM to name a cluster. Returns topic metadata dict or None."""
    excerpts = "\n".join(
        f"- {it['title']}: {(it.get('summary') or '')[:150]}"
        for it in sample_items
    )
    raw = _llm_call(TOPIC_NAMING_PROMPT.format(item_excerpts=excerpts), groq_client)
    return _parse_json_response(raw, "topic_naming")


def _classify_item(item: dict, topic: dict, groq_client) -> Optional[dict]:
    """Ask LLM to classify an item within a topic context."""
    source_rating = get_source_tier(item["source_name"])
    tier = source_rating.get("tier", "?") if source_rating else "?"
    prompt = ITEM_CLASSIFICATION_PROMPT.format(
        topic_title=topic["title"],
        item_title=item["title"],
        item_excerpt=(item.get("summary") or "")[:300],
        source_name=item["source_name"],
        tier=tier,
    )
    raw = _llm_call(prompt, groq_client)
    return _parse_json_response(raw, f"item_classification item_id={item['id']}")


# ---------------------------------------------------------------------------
# Slug / dedup
# ---------------------------------------------------------------------------

def generate_slug(title: str, entity: Optional[str] = None) -> str:
    """Lowercase hyphenated slug, max 60 chars. entity unused per spec example."""
    slug = title.lower()
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug[:60]


def _unique_slug(base: str, conn: sqlite3.Connection) -> str:
    """Append -2/-3 up to 5 attempts then a short MD5 suffix."""
    existing = {r[0] for r in conn.execute("SELECT slug FROM topics").fetchall()}
    if base not in existing:
        return base
    for i in range(2, 6):
        candidate = f"{base[:57]}-{i}"
        if candidate not in existing:
            return candidate
    import hashlib
    return base[:52] + "-" + hashlib.md5(base.encode()).hexdigest()[:7]


def find_existing_topic(
    topic_meta: dict,
    embedding: list,
    conn: sqlite3.Connection,
    threshold: float = TOPIC_MERGE_THRESHOLD,
) -> Optional[dict]:
    """
    Return matching existing topic or None.
    1. Exact slug match.
    2. Embedding cosine similarity vs topics from last 30 days.
    """
    slug = generate_slug(topic_meta.get("title", ""), topic_meta.get("entity"))

    row = conn.execute(
        "SELECT * FROM topics WHERE slug = ? AND status != 'merged'", (slug,)
    ).fetchone()
    if row:
        return dict(row)

    cutoff = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    rows = conn.execute(
        "SELECT * FROM topics WHERE status = 'active' AND last_updated_at >= ?",
        (cutoff,),
    ).fetchall()
    if not rows:
        return None

    try:
        collection = _get_chroma_collection()
        t_chroma_ids = [f"topic_{r['id']}" for r in rows]
        results = collection.get(ids=t_chroma_ids, include=["embeddings"])
        best_sim, best_topic = 0.0, None
        for chroma_id, emb in zip(results["ids"], results["embeddings"]):
            if emb is None:
                continue
            sim = _cosine_similarity(embedding, emb)
            if sim > best_sim:
                best_sim = sim
                tid = int(chroma_id.split("_")[1])
                best_topic = next((dict(r) for r in rows if r["id"] == tid), None)
        if best_sim >= threshold and best_topic:
            return best_topic
    except Exception as e:
        logger.warning(f"Ground AI: topic similarity check failed: {e}")

    return None


def _cache_topic_embedding(topic_id: int, title: str, description: Optional[str]):
    """Store topic embedding in Chroma for future dedup lookups."""
    text = f"{title} {description or ''}".strip()
    emb = _embed_text(text)
    if not emb:
        return
    try:
        collection = _get_chroma_collection()
        collection.upsert(ids=[f"topic_{topic_id}"], embeddings=[emb], documents=[text[:500]])
    except Exception as e:
        logger.warning(f"Ground AI: topic embedding cache failed: {e}")


def _follow_merge_chain(topic: dict, conn: sqlite3.Connection) -> dict:
    """Follow merged_into_topic_id chain to the canonical topic."""
    seen = set()
    while topic.get("status") == "merged" and topic.get("merged_into_topic_id"):
        if topic["id"] in seen:
            break
        seen.add(topic["id"])
        row = conn.execute("SELECT * FROM topics WHERE id = ?", (topic["merged_into_topic_id"],)).fetchone()
        if not row:
            break
        topic = dict(row)
    return topic


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def detect_topics_from_recent_items(days: int = TOPIC_DETECTION_DAYS) -> dict:
    """
    Main entry point called after ingestion.
    Returns {topics_created, topics_updated, items_classified}.
    Non-fatal: all errors are caught and logged.
    """
    result = {"topics_created": 0, "topics_updated": 0, "items_classified": 0}

    # Step 1: Fetch unassigned items
    try:
        items = _fetch_unassigned_items(days)
    except Exception as e:
        logger.warning(f"Ground AI: DB fetch failed: {e}")
        return result

    if len(items) < 10:
        logger.info(f"Ground AI: {len(items)} unassigned items < 10 minimum, skipping")
        return result

    logger.info(f"Ground AI: processing {len(items)} unassigned items")

    # Step 2: Embeddings
    try:
        embeddings = _get_or_generate_embeddings(items)
    except Exception as e:
        logger.warning(f"Ground AI: embedding stage failed: {e}")
        return result

    if not embeddings:
        logger.warning("Ground AI: no embeddings available, skipping")
        return result

    items_by_id = {it["id"]: it for it in items}
    item_ids_with_emb = list(embeddings.keys())

    # Step 3: Cluster
    try:
        clusters = _cluster(item_ids_with_emb, embeddings)
    except Exception as e:
        logger.warning(f"Ground AI: clustering failed: {e}")
        return result

    noise_ids = clusters.pop(-1, [])
    sorted_clusters = sorted(clusters.items(), key=lambda x: len(x[1]), reverse=True)

    groq_client = _get_groq_client()
    conn = _get_db()

    try:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Steps 4 & 5: Name clusters and classify items
        for _label, cluster_ids in sorted_clusters:
            cluster_items = [items_by_id[iid] for iid in cluster_ids if iid in items_by_id]
            if not cluster_items:
                continue

            # 4a. Sample representative items
            sample_ids = _sample_representative(cluster_ids, embeddings)
            sample_items = [items_by_id[iid] for iid in sample_ids if iid in items_by_id]

            # 4b. LLM name
            topic_meta = _name_cluster(sample_items, groq_client)
            if not topic_meta:
                logger.info(f"Ground AI: cluster ({len(cluster_ids)} items) discarded — no coherent topic")
                continue

            # Cluster centroid
            cluster_embs = [embeddings[iid] for iid in cluster_ids if iid in embeddings]
            centroid = np.mean(cluster_embs, axis=0).tolist() if cluster_embs else None

            # 4d. Dedup
            existing_topic = None
            if centroid:
                try:
                    existing_topic = find_existing_topic(topic_meta, centroid, conn)
                except Exception as e:
                    logger.warning(f"Ground AI: topic dedup error: {e}")

            if existing_topic:
                topic = _follow_merge_chain(existing_topic, conn)
                topic_id = topic["id"]
                conn.execute(
                    "UPDATE topics SET last_updated_at = ? WHERE id = ?", (now, topic_id)
                )
                result["topics_updated"] += 1
                logger.info(f"Ground AI: updated existing topic '{topic['title']}'")
            else:
                base_slug = topic_meta.get("slug") or generate_slug(
                    topic_meta.get("title", ""), topic_meta.get("entity")
                )
                slug = _unique_slug(base_slug, conn)
                try:
                    cursor = conn.execute(
                        """INSERT INTO topics
                           (slug, title, category, entity, description,
                            first_detected_at, last_updated_at, item_count, status)
                           VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'active')""",
                        (
                            slug,
                            topic_meta.get("title", "Untitled")[:200],
                            topic_meta.get("category", "other"),
                            topic_meta.get("entity"),
                            topic_meta.get("description"),
                            now,
                            now,
                        ),
                    )
                    topic_id = cursor.lastrowid
                    result["topics_created"] += 1
                    logger.info(f"Ground AI: created topic '{topic_meta['title']}' slug={slug}")

                    if centroid:
                        _cache_topic_embedding(topic_id, topic_meta.get("title", ""), topic_meta.get("description"))
                except sqlite3.IntegrityError as e:
                    logger.warning(f"Ground AI: topic insert failed slug={slug}: {e}")
                    conn.rollback()
                    continue

            # Step 5: Classify each item in the cluster
            topic_row = conn.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
            topic_dict = dict(topic_row) if topic_row else {"id": topic_id, "title": topic_meta.get("title", "")}

            for iid in cluster_ids:
                item = items_by_id.get(iid)
                if not item:
                    continue
                clf = _classify_item(item, topic_dict, groq_client)
                sim = (
                    _cosine_similarity(embeddings[iid], centroid)
                    if centroid and iid in embeddings
                    else 0.8
                )
                try:
                    conn.execute(
                        """INSERT OR IGNORE INTO topic_items
                           (topic_id, coverage_item_id, relevance_score, classification,
                            sentiment, excerpt, classified_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            topic_id,
                            iid,
                            round(sim, 4),
                            clf.get("classification") if clf else None,
                            clf.get("sentiment") if clf else None,
                            (clf.get("excerpt") or "")[:200] if clf else None,
                            now,
                        ),
                    )
                    result["items_classified"] += 1
                except sqlite3.IntegrityError as e:
                    logger.warning(f"Ground AI: topic_items insert failed item_id={iid}: {e}")

            # Update item_count
            count = conn.execute(
                "SELECT COUNT(*) FROM topic_items WHERE topic_id = ?", (topic_id,)
            ).fetchone()[0]
            conn.execute("UPDATE topics SET item_count = ? WHERE id = ?", (count, topic_id))

        # Step 6: Fuzzy assignment for noise items
        if noise_ids:
            cutoff30 = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
            active_topics = conn.execute(
                "SELECT id, title FROM topics WHERE status = 'active' AND last_updated_at >= ?",
                (cutoff30,),
            ).fetchall()

            topic_emb_map: dict[int, list] = {}
            if active_topics:
                try:
                    collection = _get_chroma_collection()
                    t_ids = [f"topic_{r['id']}" for r in active_topics]
                    t_results = collection.get(ids=t_ids, include=["embeddings"])
                    for chroma_id, emb in zip(t_results["ids"], t_results["embeddings"]):
                        if emb:
                            topic_emb_map[int(chroma_id.split("_")[1])] = emb
                except Exception as e:
                    logger.warning(f"Ground AI: noise assignment Chroma lookup failed: {e}")

            for noise_id in noise_ids:
                if noise_id not in embeddings:
                    continue
                noise_emb = embeddings[noise_id]
                best_sim, best_topic_id = 0.0, None

                for t_row in active_topics:
                    tid = t_row["id"]
                    if tid not in topic_emb_map:
                        continue
                    sim = _cosine_similarity(noise_emb, topic_emb_map[tid])
                    if sim > best_sim:
                        best_sim, best_topic_id = sim, tid

                if best_sim >= NOISE_ASSIGNMENT_THRESHOLD and best_topic_id:
                    try:
                        conn.execute(
                        """INSERT OR IGNORE INTO topic_items
                               (topic_id, coverage_item_id, relevance_score, classified_at)
                               VALUES (?, ?, ?, ?)""",
                            (best_topic_id, noise_id, round(best_sim, 4), now),
                        )
                        result["items_classified"] += 1
                        conn.execute(
                            "UPDATE topics SET item_count = item_count + 1, last_updated_at = ? WHERE id = ?",
                            (now, best_topic_id),
                        )
                    except sqlite3.IntegrityError as e:
                        logger.warning(f"Ground AI: noise item_id={noise_id} insert failed: {e}")

        conn.commit()

    except Exception as e:
        logger.error(f"Ground AI: unexpected error in topic detection: {e}", exc_info=True)
        conn.rollback()
    finally:
        conn.close()

    logger.info(f"Ground AI topic detection complete: {result}")
    return result
