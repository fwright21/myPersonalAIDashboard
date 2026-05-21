# embeddings.py
"""
Embeddings module - handles Ollama embeddings and ChromaDB semantic search
"""

import chromadb
import json
import os
from ollama import Client

# Initialize Ollama client
client = Client(host='http://localhost:11434')

# ChromaDB persisted to disk
CHROMA_DB_PATH = os.path.expanduser("~/Documents/AIBriefing/.chroma_db")

# Initialize ChromaDB with persistence
def init_chromadb():
    """Create/get ChromaDB collection with persistence"""
    client_chroma = chromadb.PersistentClient(path=CHROMA_DB_PATH)
    collection = client_chroma.get_or_create_collection(
        name="briefing_items",
        metadata={"hnsw:space": "cosine"}
    )
    return collection

def embed_text(text: str) -> list:
    """
    Embed text using Ollama's nomic-embed-text model
    """
    try:
        text_to_embed = text[:1000] if text else "empty"
        
        print(f"[EMBED] Embedding: {text_to_embed[:50]}...")
        
        response = client.embeddings(
            model="nomic-embed-text",
            prompt=text_to_embed
        )
        
        embedding = response["embedding"]
        print(f"[EMBED] Created embedding ({len(embedding)} dimensions)")
        return embedding
        
    except Exception as e:
        print(f"[EMBED] Error: {e}")
        return None

def add_to_chromadb(item_id: str, text: str, metadata: dict) -> bool:
    """
    Add an item to ChromaDB with its embedding
    """
    try:
        embedding = embed_text(text)
        if not embedding:
            return False
        
        collection = init_chromadb()
        
        collection.upsert(
            ids=[str(item_id)],
            embeddings=[embedding],
            documents=[text[:500]],
            metadatas=[metadata]
        )
        
        return True
        
    except Exception as e:
        print(f"[CHROMADB] Error: {e}")
        return False

def semantic_search(query: str, limit: int = 10) -> list:
    """
    Search ChromaDB by semantic similarity
    """
    try:
        print(f"\n[SEARCH] Searching for: '{query}'")

        query_embedding = embed_text(query)
        if not query_embedding:
            return []

        collection = init_chromadb()

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=limit,
            include=["documents", "metadatas", "distances"]
        )

        matches = []
        if results["documents"] and len(results["documents"]) > 0:
            for i, doc in enumerate(results["documents"][0]):
                similarity = 1 - results["distances"][0][i]
                meta = results["metadatas"][0][i]

                match = {
                    "id": meta.get("id", "unknown"),
                    "text": doc[:200],
                    "similarity": round(similarity, 3),
                    "source": meta.get("source", "unknown"),
                    "url": meta.get("url", ""),
                    "title": meta.get("title", ""),
                }
                matches.append(match)

        print(f"[SEARCH] Found {len(matches)} results")
        return matches

    except Exception as e:
        print(f"[SEARCH] Error: {e}")
        return []

def populate_embeddings_from_database():
    """
    Populate ChromaDB with existing SavedPost items from database
    """
    try:
        from database import Session, SavedPost
        
        print("\n[POPULATE] Indexing all saved posts from database...")
        
        session = Session()
        posts = session.query(SavedPost).all()
        session.close()
        
        if not posts:
            print("[POPULATE] No saved posts found")
            return 0
        
        print(f"[POPULATE] Found {len(posts)} posts, indexing...")

        # Build a set of save_ids that already have good insights — skip raw post entries for these
        from database import Session as _Session, ItemInsight as _ItemInsight
        _session = _Session()
        has_good_insight = {
            i.save_id for i in _session.query(_ItemInsight).all()
            if i.title and i.title not in ("Unknown item", "") and i.signal_level != "low"
        }
        _session.close()

        count = 0
        for i, post in enumerate(posts):
            # Skip raw post if a good insight exists — the insight entry is a better representation
            if post.id in has_good_insight:
                continue

            metadata = {
                "id": str(post.id),
                "source": post.source,
                "date": post.date,
                "url": post.url or "",
                "title": "",
            }
            
            success = add_to_chromadb(
                item_id=f"post-{post.id}",
                text=post.content,
                metadata=metadata
            )
            
            if success:
                count += 1
            
            if (i + 1) % 10 == 0:
                print(f"[POPULATE] Progress: {i + 1}/{len(posts)}")
        
        print(f"[POPULATE] Indexed {count}/{len(posts)} posts")
        return count
    
    except Exception as e:
        print(f"[POPULATE] Error: {e}")
        return 0

def populate_embeddings_from_insights():
    """
    Populate ChromaDB with ItemInsight records — richer than raw SavedPost content.
    Uses title + summary + why_interesting + tags as the embedding text.
    """
    try:
        from database import Session, ItemInsight, SavedPost

        print("\n[POPULATE] Indexing ItemInsights from database...")

        session = Session()
        insights = session.query(ItemInsight).all()

        # Build a lookup of save_id -> url from SavedPost
        posts = session.query(SavedPost).all()
        url_by_save_id = {p.id: p.url or "" for p in posts}
        session.close()

        if not insights:
            print("[POPULATE] No insights found")
            return 0

        print(f"[POPULATE] Found {len(insights)} insights, indexing...")

        count = 0
        for insight in insights:
            # Skip low-signal / unanalysable insights — they add noise to search
            if insight.title in ("Unknown item", "") or insight.signal_level == "low":
                continue

            import json as _json
            tags = []
            try:
                tags = _json.loads(insight.tags_json or "[]")
            except Exception:
                pass

            text = f"{insight.title}. {insight.summary or ''}. {insight.why_interesting or ''}. Tags: {', '.join(tags)}"
            url = url_by_save_id.get(insight.save_id, "")

            metadata = {
                "id": str(insight.id),
                "source": "insight",
                "date": insight.date or "",
                "url": url,
                "title": insight.title or "",
            }

            success = add_to_chromadb(
                item_id=f"insight-{insight.id}",
                text=text,
                metadata=metadata,
            )

            if success:
                count += 1

        print(f"[POPULATE] Indexed {count}/{len(insights)} insights")
        return count

    except Exception as e:
        print(f"[POPULATE] Error: {e}")
        return 0


if __name__ == "__main__":
    print("=" * 50)
    print("TESTING EMBEDDINGS")
    print("=" * 50)