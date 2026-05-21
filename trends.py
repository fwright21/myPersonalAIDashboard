import os
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from langchain_groq import ChatGroq

llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.7)


def generate_trend_takeaways(topic_velocity: dict, top_saves: list) -> str:
    """Generate intelligent trend takeaways using LLM."""
    if not topic_velocity:
        return "Not enough data to generate trends yet."

    sorted_topics = sorted(
        topic_velocity.items(), key=lambda x: x[1]["current"], reverse=True
    )[:8]

    topic_lines = []
    for tag, data in sorted_topics:
        arrow = (
            "↑"
            if data["velocity"] == "rising"
            else "↓"
            if data["velocity"] == "falling"
            else "→"
        )
        topic_lines.append(
            f"- {tag}: {data['current']} this week ({arrow} {data['previous']} last week)"
        )

    topics_text = "\n".join(topic_lines)

    save_titles = [
        s.get("title", "") or s.get("content", "")[:60]
        for s in top_saves[:5]
        if s.get("title") or s.get("content")
    ]
    saves_text = "\n".join([f"- {t}" for t in save_titles])

    prompt = f"""You are an AI trends analyst. Based on the following data from a personal AI learning tracker:

RECURRING TOPICS (with velocity):
{topics_text}

RECENT SAVED ITEMS:
{saves_text}

Generate 2-3 short, actionable insights about what's trending in AI right now. Focus on:
- Topics that are rising fast (potential learning priorities)
- Patterns in what content you're saving
- One specific action recommendation

Keep each insight to one sentence. Be specific about topic names. Start with an emoji."""

    try:
        response = llm.invoke(prompt)
        return response.content
    except Exception as e:
        print(f"Error generating trend takeaways: {e}")
        return "Unable to generate insights at this time."


def generate_focus_predictions(topic_velocity: dict, prediction_sources: list) -> str:
    """Generate forward-looking predictions based on specialist sources + velocity."""
    if not prediction_sources:
        return "No specialist predictions available yet. Run the briefing to fetch latest sources."

    source_text = ""
    for pred in prediction_sources[:6]:
        source_text += f"- [{pred.source_name}] {pred.title}: {pred.summary[:150]}\n"

    velocity_text = ""
    if topic_velocity:
        rising = [t for t, d in topic_velocity.items() if d["velocity"] == "rising"]
        if rising:
            velocity_text = f"Topics rising in your saves: {', '.join(rising[:5])}"

    prompt = f"""You are an AI futurist and prediction analyst. Based on specialist AI researcher predictions, generate what's coming next.

SPECIALIST PREDICTIONS (from State of AI, Latent Space, YouTube):
{source_text}

{velocity_text}

Generate 2-3 forward-looking predictions about what will matter in AI in the next 1-3 months. Focus on:
- What specific topics/technologies are predicted to grow
- One concrete action the user should take to prepare
- What timing ("soon", "this quarter", etc.)

Keep each prediction to 1-2 sentences. Be specific about topics (e.g., "MCP", "agents", "fine-tuning"). Start with an emoji."""

    try:
        response = llm.invoke(prompt)
        return response.content
    except Exception as e:
        print(f"Error generating predictions: {e}")
        return "Unable to generate predictions at this time."


if __name__ == "__main__":
    from database import (
        get_topic_velocity,
        get_saves_with_insights,
        get_prediction_sources,
    )

    velocity = get_topic_velocity(days=7)
    saves = get_saves_with_insights(days=7)
    preds = get_prediction_sources(days=7)

    print("=== TREND TAKEAWAYS ===")
    takeaways = generate_trend_takeaways(velocity, saves)
    print(takeaways)

    print("\n=== FOCUS PREDICTIONS ===")
    predictions = generate_focus_predictions(velocity, preds)
    print(predictions)
