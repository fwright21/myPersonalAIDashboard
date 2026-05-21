# visualize_embeddings.py
"""
Visualize what topics are in your ChromaDB embeddings
"""

from embeddings import init_chromadb
from database import Session, SavedPost
import json

def show_saved_posts_summary():
    """Show what's actually in your database"""
    print("\n" + "=" * 60)
    print("YOUR SAVED POSTS SUMMARY")
    print("=" * 60)
    
    session = Session()
    posts = session.query(SavedPost).all()
    session.close()
    
    print(f"\nTotal posts: {len(posts)}\n")
    
    # Show first 20
    print("Sample of your saved posts:")
    print("-" * 60)
    
    for i, post in enumerate(posts[:20]):
        # Truncate content
        content = post.content[:100] if len(post.content) > 100 else post.content
        url = post.url if post.url else "No URL"
        print(f"\n{i+1}. {content}...")
        print(f"   Source: {post.source} | URL: {url[:50]}")
    
    print(f"\n... and {len(posts) - 20} more posts")

def show_chromadb_contents():
    """Show what's in ChromaDB"""
    print("\n" + "=" * 60)
    print("CHROMADB CONTENTS")
    print("=" * 60)
    
    collection = init_chromadb()
    
    # Get all items
    all_items = collection.get(include=["documents", "metadatas"])
    
    print(f"\nTotal items in ChromaDB: {len(all_items['ids'])}")
    
    if len(all_items['ids']) == 0:
        print("ChromaDB is EMPTY! Need to populate first.")
        return
    
    print("\nFirst 15 items:")
    print("-" * 60)
    
    for i in range(min(15, len(all_items['ids']))):
        doc = all_items['documents'][i][:100]
        meta = all_items['metadatas'][i]
        print(f"\n{i+1}. {doc}...")
        print(f"   Source: {meta.get('source')} | Date: {meta.get('date')}")

def test_simple_searches():
    """Test searches with simple terms that might exist"""
    print("\n" + "=" * 60)
    print("TESTING SIMPLE SEARCHES")
    print("=" * 60)
    
    from embeddings import semantic_search
    
    # Try very simple, common terms
    test_terms = [
        "AI",
        "model",
        "learning",
        "code",
        "link",
        "github",
        "python",
        "data",
        "open",
        "new"
    ]
    
    print("\nTesting what search terms actually find results:")
    print("-" * 60)
    
    for term in test_terms:
        results = semantic_search(term, limit=3)
        if len(results) > 0:
            print(f"\n'{term}': Found {len(results)} results")
            for r in results[:2]:
                print(f"  - {r['text'][:80]}... (similarity: {r['similarity']})")
        else:
            print(f"\n'{term}': No results")

if __name__ == "__main__":
    show_saved_posts_summary()
    show_chromadb_contents()
    test_simple_searches()