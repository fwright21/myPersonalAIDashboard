# evaluator.py
"""
Evaluator module - uses local Ollama to score items on substance vs hype
With detailed analysis of advantages and disadvantages
"""

import json
import re
from ollama import Client

# Initialize Ollama client
client = Client(host='http://localhost:11434')

def evaluate_resource(content: str, title: str = "") -> dict:
    """
    Use Ollama to deeply evaluate a resource
    
    Returns detailed analysis including:
    - substance/hype scores
    - advantages & disadvantages
    - key takeaways
    - recommendation
    """
    
    try:
        print(f"\n[EVAL] Evaluating: {title or content[:50]}...")
        
        # Build the prompt
        prompt = f"""
Deeply analyze this content on substance vs hype.

TITLE: {title if title else "Untitled"}
CONTENT: {content[:800]}

Evaluate and provide:

1. substance (0-1): How much useful, novel insight? 
2. hype (0-1): How much marketing fluff, exaggeration, buzzwords?

3. advantages: List 2-3 key benefits or valuable points
4. disadvantages: List 2-3 limitations, gaps, or concerns
5. key_takeaway: 1 sentence of the main insight
6. time_investment: How long to digest? (5min, 20min, 2hours, 5+ hours)
7. topics: 2-3 relevant topics
8. recommendation: "deep_dive" OR "skim" OR "archive"

Rules:
- If substance > 0.7 and hype < 0.4: "deep_dive"
- If substance > 0.4: "skim"
- Else: "archive"

Respond ONLY as JSON, no markdown or extra text:
{{
  "substance": 0.8,
  "hype": 0.2,
  "advantages": ["advantage1", "advantage2", "advantage3"],
  "disadvantages": ["limitation1", "limitation2", "limitation3"],
  "key_takeaway": "The main insight in one sentence",
  "time_investment": "20min",
  "topics": ["topic1", "topic2"],
  "recommendation": "deep_dive"
}}
"""
        
        # Call Ollama
        response = client.generate(
            model="qwen2.5:1.5b",
            prompt=prompt,
            stream=False
        )
        
        # Extract response text
        result_text = response["response"].strip()
        print(f"[EVAL] Got response: {result_text[:100]}...")
        
        # FIX: Strip markdown code blocks if present
        result_text = re.sub(r'^```(?:json)?\n', '', result_text)  # Remove opening ```json
        result_text = re.sub(r'\n```$', '', result_text)  # Remove closing ```
        result_text = result_text.strip()
        
        # Parse JSON
        result = json.loads(result_text)
        
        print(f"[EVAL] ✅ Evaluated: {result['recommendation'].upper()} (substance: {result['substance']:.0%})")
        return result
    
    except json.JSONDecodeError as e:
        print(f"[EVAL] ❌ JSON parse error: {e}")
        print(f"[EVAL] Cleaned text: {result_text[:200]}")
        return {
            "substance": 0.5,
            "hype": 0.5,
            "advantages": [],
            "disadvantages": [],
            "key_takeaway": "Could not evaluate",
            "time_investment": "unknown",
            "topics": [],
            "recommendation": "skim"
        }
    
    except Exception as e:
        print(f"[EVAL] ❌ Error: {e}")
        return None

def print_evaluation(result: dict, title: str = ""):
    """Pretty print the evaluation results"""
    if not result:
        print("  ❌ Evaluation failed")
        return
    
    print(f"\n  📊 EVALUATION RESULTS")
    print(f"  {'=' * 40}")
    print(f"  Substance: {result['substance']:.0%}")
    print(f"  Hype:      {result['hype']:.0%}")
    print(f"  Recommendation: {result['recommendation'].upper()}")
    print(f"  Time: {result.get('time_investment', 'unknown')}")
    print(f"  Topics: {', '.join(result.get('topics', []))}")
    
    print(f"\n  💡 Key Takeaway:")
    print(f"  {result.get('key_takeaway', 'N/A')}")
    
    print(f"\n  ✅ Advantages:")
    for adv in result.get('advantages', []):
        print(f"    • {adv}")
    
    print(f"\n  ⚠️ Disadvantages:")
    for dis in result.get('disadvantages', []):
        print(f"    • {dis}")

# Test function
if __name__ == "__main__":
    print("=" * 50)
    print("TESTING EVALUATOR (DEEP ANALYSIS)")
    print("=" * 50)
    
    # Test 1: Real substance
    print("\n[TEST 1] Technical Deep Dive")
    content1 = """
    Voice agents are AI systems that combine speech recognition, natural language understanding,
    and text-to-speech synthesis. They use transformer models to understand context and generate
    coherent responses. Key challenges: latency (sub-500ms needed), accent handling (regional variations),
    context retention (multi-turn conversations). Implementation requires careful prompt engineering
    for tone, personality, and error handling. Consider using local models for privacy.
    """
    result1 = evaluate_resource(content1, title="Voice Agents Technical Deep Dive")
    print_evaluation(result1)
    
    # Test 2: Pure hype
    print("\n\n[TEST 2] Marketing Fluff")
    content2 = """
    REVOLUTIONARY AI-POWERED SOLUTION!!!
    This groundbreaking platform will TRANSFORM your business overnight!
    Using cutting-edge machine learning and blockchain technology,
    we guarantee 10000% ROI! Limited spots available. Act now!
    Join thousands of satisfied customers.
    """
    result2 = evaluate_resource(content2, title="Amazing AI Product Launch")
    print_evaluation(result2)
    
    # Test 3: Mixed
    print("\n\n[TEST 3] Balanced Analysis")
    content3 = """
    Prompt engineering is an important skill for working with LLMs. By using techniques 
    like few-shot learning and chain-of-thought reasoning, you can dramatically improve 
    model outputs. However, it's not magic—sometimes even the best prompts can't overcome 
    model limitations. Best practices include testing multiple variations, using clear 
    instructions, and understanding your model's training data and biases.
    """
    result3 = evaluate_resource(content3, title="Prompt Engineering Best Practices")
    print_evaluation(result3)
    
    print("\n" + "=" * 50)
    print("TESTS COMPLETE")
    print("=" * 50)