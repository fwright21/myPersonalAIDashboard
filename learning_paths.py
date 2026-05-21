 # learning_paths.py
"""
Learning paths module - curated by an AI trend expert always ahead of the curve
"""

import json
import os
import re
from groq import Groq
from dotenv import load_dotenv
from embeddings import semantic_search
from evaluator import evaluate_resource

load_dotenv()
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
GROQ_MODEL = "llama-3.3-70b-versatile"

def generate_learning_path(topic: str) -> dict:
    """
    Generate a trend-focused learning path curated by an AI expert
    who is always ahead of the game, experimenting, and has unlimited resources
    
    Takes: topic string (e.g., "voice agents")
    Returns: curated path with frontier insights, not just basics
    """
    
    try:
        print(f"\n[TREND] Generating trend expert path for '{topic}'...")
        
        # 1. Search for resources on topic
        resources = semantic_search(topic, limit=12)
        
        if not resources:
            print(f"[TREND] ❌ No resources found on '{topic}'")
            return {"error": f"No resources found on '{topic}'"}
        
        print(f"[TREND] Found {len(resources)}, now curating as trend expert...")
        
        # 2. Format resources for curator — include titles and URLs
        resource_text = "\n".join([
            f"{i+1}. [{r.get('title') or r['source']}] {r['text'][:150]} (relevance: {r['similarity']:.0%})"
            + (f"\n   Link: {r['url']}" if r.get('url') else "")
            for i, r in enumerate(resources)
        ])
        
        # 3. Ask Ollama as a TREND EXPERT, not a teacher
        prompt = f"""
You are an AI trend expert. You're always ahead of the curve, experimenting with cutting-edge tech,
have unlimited resources, and your job is to spot emerging patterns and be first to understand them.

Given these resources on '{topic}', curate them as if you're briefing another AI researcher/entrepreneur
who wants to:
1. Understand what's emerging RIGHT NOW
2. Spot what's overhyped vs. genuinely novel
3. Know what the frontier is pushing
4. Find the key experiments/projects happening
5. Get ahead of the curve before it becomes mainstream

TOPIC: {topic}
RESOURCES:
{resource_text}

Create a curated exploration path that includes:
1. What's the current frontier? (what are cutting-edge builders doing?)
2. What should I read/explore FIRST to understand the wave?
3. What are people NOT talking about yet? (the gap)
4. What should I experiment with?
5. What's the likely trajectory? (where is this heading?)

Return ONLY as JSON, no markdown:
{{
  "frontier_status": "What's happening at the bleeding edge right now",
  "critical_gap": "What everyone is missing or not talking about",
  "path": [
    {{
      "position": 1,
      "resource": "Title",
      "why_now": "Why this matters RIGHT NOW (not historical context)",
      "trend_signal": "What does this tell us about where things are going?",
      "experiment": "What should YOU try with this knowledge?",
      "time": "20min"
    }},
    {{
      "position": 2,
      "resource": "Next resource",
      "why_now": "Why this builds on the previous insight",
      "trend_signal": "What pattern emerges?",
      "experiment": "How to test this yourself",
      "time": "45min"
    }}
  ],
  "next_frontier": "Where this is heading in 3-6 months",
  "your_move": "What should you do to get ahead?"
}}

Frame this for someone who wants to be AHEAD of the trend, not just learning it.
Be specific about experiments, tools, and what's actually new.
"""
        
        # 4. Call Groq
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": "You are an AI trend expert. Return only valid JSON, no markdown."},
                {"role": "user", "content": prompt},
            ],
        )

        result_text = response.choices[0].message.content.strip()
        print(f"[TREND] Got response: {result_text[:100]}...")

        # 5. Clean JSON (remove markdown fences if present)
        result_text = re.sub(r'^```(?:json)?\n?', '', result_text)
        result_text = re.sub(r'\n?```$', '', result_text)
        result_text = result_text.strip()
        
        # 6. Parse JSON
        path = json.loads(result_text)

        
        print(f"[TREND] ✅ Generated trend expert path")
        return path
    
    except json.JSONDecodeError as e:
        print(f"[TREND] ❌ JSON parse error: {e}")
        print(f"[TREND] Response: {result_text[:200]}")
        # Fallback
        return {
            "frontier_status": "Could not parse trend analysis",
            "critical_gap": "See raw resources",
            "path": [
                {
                    "position": i+1,
                    "resource": r["text"][:100],
                    "why_now": "High relevance",
                    "trend_signal": "Emerging pattern",
                    "experiment": "Explore and experiment",
                    "time": "Unknown"
                }
                for i, r in enumerate(resources[:5])
            ]
        }
    
    except Exception as e:
        print(f"[TREND] ❌ Error: {e}")
        return None

def print_trend_path(analysis: dict, topic: str = ""):
    """Pretty print the trend expert analysis"""
    if not analysis or "error" in analysis:
        print(f"  ❌ No analysis generated")
        return
    
    print(f"\n  🚀 TREND EXPERT BRIEFING: '{topic}'")
    print(f"  {'=' * 60}")
    
    # Frontier status
    print(f"\n  🌊 CURRENT FRONTIER:")
    print(f"  {analysis.get('frontier_status', 'N/A')}")
    
    # Critical gap
    print(f"\n  ⚡ THE GAP (What's NOT being discussed):")
    print(f"  {analysis.get('critical_gap', 'N/A')}")
    
    # Curated path
    print(f"\n  📚 YOUR EXPLORATION PATH:")
    for step in analysis.get('path', []):
        print(f"\n    Step {step.get('position', '?')}")
        print(f"    📖 {step.get('resource', 'Unknown')}")
        print(f"    ⏱️  {step.get('time', 'Unknown')}")
        print(f"    🔮 Why NOW: {step.get('why_now', '')}")
        print(f"    📈 Trend signal: {step.get('trend_signal', '')}")
        print(f"    🧪 Experiment: {step.get('experiment', '')}")
    
    # Next frontier
    print(f"\n  🎯 NEXT FRONTIER (3-6 months):")
    print(f"  {analysis.get('next_frontier', 'N/A')}")
    
    # Your move
    print(f"\n  🎬 YOUR MOVE:")
    print(f"  {analysis.get('your_move', 'N/A')}")

def populate_embeddings_from_database():
    """
    Populate ChromaDB with existing SavedPost items from database
    Run this once to index all your saved items
    """
    try:
        from database import Session, SavedPost
        
        print("\n[POPULATE] Indexing all saved posts from database...")
        
        session = Session()
        posts = session.query(SavedPost).all()
        session.close()
        
        if not posts:
            print("[POPULATE] ❌ No saved posts found in database")
            return 0
        
        print(f"[POPULATE] Found {len(posts)} posts, indexing...")
        
        count = 0
        for post in posts:
            metadata = {
                "id": str(post.id),
                "source": post.source,
                "date": post.date,
                "url": post.url or ""
            }
            
            success = add_to_chromadb(
                item_id=f"post-{post.id}",
                text=post.content,
                metadata=metadata
            )
            
            if success:
                count += 1
            
            if count % 5 == 0:
                print(f"[POPULATE] Progress: {count}/{len(posts)}")
        
        print(f"[POPULATE] ✅ Indexed {count}/{len(posts)} posts")
        return count
    
    except Exception as e:
        print(f"[POPULATE] ❌ Error: {e}")
        return 0    

# Test function
if __name__ == "__main__":
    print("=" * 60)
    print("TESTING TREND EXPERT LEARNING PATHS")
    print("=" * 60)
    
    # Test 1: Emerging tech
    print("\n[TEST 1] Trend briefing on 'voice agents'")
    analysis1 = generate_learning_path("voice agents")
    print_trend_path(analysis1, "Voice Agents")
    
    # Test 2: Hot topic
    print("\n\n[TEST 2] Trend briefing on 'multi-agent systems'")
    analysis2 = generate_learning_path("multi-agent systems")
    print_trend_path(analysis2, "Multi-Agent Systems")
    
    print("\n" + "=" * 60)
    print("BRIEFINGS COMPLETE")
    print("=" * 60)