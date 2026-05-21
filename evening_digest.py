import os
import json
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from database import (
    get_todays_saves,
    get_recent_briefings,
    get_recent_insights,
    get_recurring_tags,
    save_item_insight,
    upsert_item_insight,
    save_daily_digest,
    init_db,
    get_saves_needing_fresh_insights,
    get_action_stats,
    get_unacted_saves_count,
)
from embeddings import add_to_chromadb
from learning_paths import generate_learning_path, print_trend_path

load_dotenv(Path(__file__).parent / ".env")

llm = ChatGroq(model="llama-3.3-70b-versatile", api_key=os.getenv("GROQ_API_KEY"))


def classify_item(content, url):
    text = (content or "").lower()
    url_lower = (url or "").lower()
    content_str = content or ""

    if "IMAGE ANALYSIS:" in content_str:
        if "linkedin.com" in url_lower:
            return "LinkedIn Post"
        if "instagram.com/reel" in url_lower:
            return "Instagram Reel"
        if "instagram.com/p/" in url_lower:
            return "Instagram Post"
        return "Image Analysis"
    if "GITHUB REPO:" in content_str:
        return "GitHub Repo"
    if "INSTAGRAM REEL TRANSCRIPT" in content_str:
        return "Instagram Reel"
    if "instagram.com/reel" in url_lower:
        return "Instagram Reel"
    if "instagram.com/p/" in url_lower:
        return "Instagram Post"
    if "linkedin.com" in url_lower:
        return "LinkedIn Post"
    if "reddit.com" in url_lower:
        return "Reddit"
    if "docs" in url_lower or "documentation" in text:
        return "Docs / Resource"
    return "Link"


def clean_transcript(text):
    """Basic cleanup for common transcription errors"""
    if not text:
        return text
    replacements = {
        "Cloud ": "Claude ",
        "Thropic": "Anthropic",
        "Anthrobic": "Anthropic",
        "chat gbt": "ChatGPT",
        "chat GPT": "ChatGPT",
        "open ai": "OpenAI",
        "langchain": "LangChain",
    }
    for wrong, right in replacements.items():
        text = text.replace(wrong, right)
    # Remove repeated filler
    import re

    text = re.sub(r"\b(\w+)( \1\b)+", r"\1", text)
    return text.strip()


def truncate_text(text, max_chars=1200):
    if not text:
        return ""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rsplit(" ", 1)[0] + "..."


def is_low_signal(save):
    """Detect saves that are just raw URLs with no useful content"""
    content = save.content.strip() if save.content else ""
    if not content:
        return True
    # If content is basically just the URL
    if content.strip() == (save.url or "").strip():
        return True
    # Very short content with no real text
    if len(content) < 30:
        return True
    return False


def format_single_save_for_note(save, item_number):
    content = save.content.strip() if save.content else ""
    # Clean transcript if present
    if "INSTAGRAM REEL TRANSCRIPT" in content:
        content = clean_transcript(content)
    url = save.url.strip() if save.url else "No URL"
    item_type = classify_item(content, save.url)

    return f"""ITEM {item_number}
TYPE: {item_type}
TIME: {save.created_at.strftime("%H:%M")}
URL: {url}
CONTENT:
{truncate_text(content, 1400)}
"""


def parse_note_response(response, item_number, item_type):
    lines = [line.strip() for line in response.splitlines() if line.strip()]

    note = {
        "item_number": item_number,
        "type": item_type,
        "title": f"Saved item {item_number}",
        "summary": "",
        "why_interesting": "",
        "tags": [],
    }

    for line in lines:
        if line.startswith("TITLE:"):
            note["title"] = line.replace("TITLE:", "", 1).strip()
        elif line.startswith("SUMMARY:"):
            note["summary"] = line.replace("SUMMARY:", "", 1).strip()
        elif line.startswith("WHY:"):
            note["why_interesting"] = line.replace("WHY:", "", 1).strip()
        elif line.startswith("TAGS:"):
            tags_str = line.replace("TAGS:", "", 1).strip()
            if tags_str and tags_str.lower() != "none":
                note["tags"] = [
                    tag.strip().lower() for tag in tags_str.split(",") if tag.strip()
                ]

    if not note["summary"]:
        note["summary"] = "No summary generated."
    if not note["why_interesting"]:
        note["why_interesting"] = (
            "Saved today and likely relevant to your current interests."
        )

    return note


def fallback_note_for_save(save, item_number):
    content = save.content.strip() if save.content else ""
    item_type = classify_item(content, save.url)
    preview = truncate_text(content.replace("\n", " "), 180)
    if content.startswith("INSTAGRAM REEL TRANSCRIPT:"):
        preview = preview.replace("INSTAGRAM REEL TRANSCRIPT:", "").strip()

    return {
        "item_number": item_number,
        "type": item_type,
        "title": preview[:60] + ("..." if len(preview) > 60 else ""),
        "summary": preview,
        "why_interesting": "Saved today and likely relevant to your current AI/tooling interests.",
        "tags": [],
    }


def generate_structured_notes(saves):
    notes = []

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """You are turning one saved item into a compact structured research note.

Be concrete and faithful to the item content.
If the item contains an Instagram reel transcript, rely on the transcript itself.
Do not guess details that are not present.
Keep the title short and recognisable.
The summary should be one sentence.
The why field should explain why the item matters, what signal it gives, or why it might be useful.
Tags must be specific and compound — never single generic words like "ai", "automation", "coding", "technology", "tools", or "post".
Instead use hyphenated descriptors that name the exact topic, tool, or use-case, e.g.:
  claude-code-skills, voice-agent-api, multi-agent-orchestration, rag-pipeline, browser-automation,
  gemini-vision-api, instagram-content-tools, linkedin-outreach-ai, github-copilot-workflow,
  llm-evaluation, prompt-engineering-patterns, ai-content-creation, open-source-llm, fine-tuning-techniques.
Each tag must be at least two words joined by a hyphen. Maximum 4 tags per item.

If there is not enough information to write a meaningful note, write:
TITLE: Unknown item
SUMMARY: No useful content available to analyse.
WHY: Saved by the user, but content could not be analysed.
TAGS: none

Return exactly this format and nothing else:

TITLE: short recognisable title
SUMMARY: one-sentence summary
WHY: one or two sentences on why it matters
TAGS: tag1, tag2, tag3

Do not use markdown.
Do not add commentary before or after.
""",
            ),
            (
                "human",
                """Create a structured note for this item:

{item}
""",
            ),
        ]
    )

    chain = prompt | llm | StrOutputParser()

    for i, save in enumerate(saves, 1):
        item_text = format_single_save_for_note(save, i)
        item_type = classify_item(save.content, save.url)
        low_signal = is_low_signal(save)

        if low_signal:
            note = {
                "item_number": i,
                "type": item_type,
                "title": "Unknown item",
                "summary": "No useful content available to analyse.",
                "why_interesting": "Saved by the user, but content could not be analysed.",
                "tags": [],
                "signal_level": "low",
            }
        else:
            try:
                response = chain.invoke({"item": item_text})
                note = parse_note_response(response, i, item_type)
                note["signal_level"] = "normal"
            except Exception as e:
                print(f"⚠️ Failed to generate note for item {i}: {e}")
                note = fallback_note_for_save(save, i)
                note["signal_level"] = "normal"

        # Save to database (upsert so backfilled posts get updated, not duplicated)
        try:
            upsert_item_insight(
                save_id=save.id,
                title=note["title"],
                summary=note["summary"],
                why_interesting=note["why_interesting"],
                tags=note.get("tags", []),
                item_type=note["type"],
                signal_level=note.get("signal_level", "normal"),
            )
        except Exception as e:
            print(f"⚠️ Could not save insight to DB: {e}")

        # Index insight into ChromaDB for semantic search (skip low-signal items)
        try:
            if note.get("signal_level") == "low" or note.get("title") == "Unknown item":
                continue
            tags_list = note.get("tags", [])
            text = f"{note['title']}. {note.get('summary', '')}. {note.get('why_interesting', '')}. Tags: {', '.join(tags_list)}"
            add_to_chromadb(
                item_id=f"insight-{save.id}-{i}",
                text=text,
                metadata={
                    "id": str(save.id),
                    "source": "insight",
                    "date": datetime.now().strftime("%Y-%m-%d"),
                    "url": save.url or "",
                    "title": note["title"],
                },
            )
        except Exception as e:
            print(f"⚠️ Could not index insight to ChromaDB: {e}")

        note["save_id"] = save.id
        notes.append(note)

    return notes


def format_notes_for_digest(notes):
    formatted = []
    for note in notes:
        if note.get("signal_level") == "low":
            continue  # skip low signal items from digest
        tags = ", ".join(note.get("tags", [])) if note.get("tags") else "none"
        formatted.append(
            f"""ITEM {note.get("item_number")}
TYPE: {note.get("type", "Unknown")}
TITLE: {note.get("title", "Untitled")}
SUMMARY: {note.get("summary", "")}
WHY INTERESTING: {note.get("why_interesting", "")}
TAGS: {tags}
"""
        )
    return "\n\n".join(formatted)


def build_trend_context():
    """Build recurring signals from last 7 days of insights"""
    recurring_tags = get_recurring_tags(days=7, min_count=2)
    recent_insights = get_recent_insights(days=7)
    recent_digests = get_recent_digests_text()

    if not recurring_tags:
        return "", ""

    tag_lines = "\n".join(
        [
            f"- '{tag}' appeared {count} times"
            for tag, count in sorted(recurring_tags.items(), key=lambda x: -x[1])
        ]
    )

    recent_titles = []
    for insight in recent_insights[:20]:
        if insight.title and insight.title != "Unknown item":
            recent_titles.append(f"- {insight.date}: {insight.title}")

    trend_context = f"""RECURRING TAGS FROM LAST 7 DAYS:
{tag_lines}

RECENT SAVED ITEMS (for pattern detection):
{chr(10).join(recent_titles[:15])}
"""
    return trend_context, recurring_tags


def get_recent_digests_text():
    from database import get_recent_digests

    digests = get_recent_digests(days=3)
    if not digests:
        return ""
    text = ""
    for d in digests:
        text += f"--- {d.digest_date} ---\n{d.digest_text[:400]}\n\n"
    return text


def generate_evening_digest():
    init_db()
    date_str = datetime.now().strftime("%A, %B %d %Y")

    saves = get_todays_saves()

    # Also include older saves that have been backfilled but still have poor insights
    backfilled = get_saves_needing_fresh_insights()
    backfilled_ids = {s.id for s in saves}
    extra_saves = [s for s in backfilled if s.id not in backfilled_ids]
    if extra_saves:
        print(
            f"📥 Including {len(extra_saves)} backfilled saves that need fresh insights..."
        )
        saves = list(saves) + extra_saves

    if not saves:
        print("Nothing saved today — no evening digest to generate!")
        return

    print("🧩 Generating structured notes...")
    notes = generate_structured_notes(saves)
    notes_content = format_notes_for_digest(notes)

    # Build trend context from last 7 days
    trend_context, recurring_tags = build_trend_context()

    # Recent briefings for morning context
    recent = get_recent_briefings(days=3)
    recent_context = ""
    for b in recent[:3]:
        recent_context += f"--- {b.date} ---\n{b.briefing_text[:400]}\n\n"

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """You are a sharp personal AI curator writing a high-signal evening briefing.

You are working from structured notes distilled from today's saved items.
Your job is to identify the strongest patterns, the most interesting posts, the most useful tools, and the key ideas emerging from those notes.

Important rules:
- Prefer synthesis over listing.
- Be selective. It is better to mention 5 strong things than 20 weak ones.
- Be specific and concrete.
- Refer back to actual items when making a point.
- Highlight what is genuinely interesting, high-signal, surprising, practically useful, repeated, or overhyped.
- If several items repeat the same theme, group them into one trend.
- Avoid vague wording like "you seem interested in AI and technology."
- Avoid broad generic framing such as "AI is advancing rapidly" unless you immediately make it specific.
- Prefer observations like "AI coding is becoming a workflow stack" or "AI curation is emerging as a product category."
- When identifying trends, explain what kind of shift they point to.
- When selecting interesting posts, explain why they stood out beyond just summarising them.
- Use sharper language and clearer opinions.
- Do not invent details not present in the notes.
- Write like an insightful analyst-friend, not a generic assistant.
- No intro paragraph.
- No closing paragraph.
- Skip low-information items entirely.
- Do NOT end with offers to help or phrases like "I hope this helps".
- End with a punchy one-liner hot take.

Try to sound like a genuinely good curator with taste, not a generic AI recap bot.
""",
            ),
            (
                "human",
                """Here are today's structured notes for {date}:

{notes}

RECURRING SIGNALS FROM LAST 7 DAYS (use this to identify what keeps coming up):
{trend_context}

Recent morning briefing context (optional):
{recent}

Write an evening digest with exactly these sections:

🌊 TOP TRENDS TODAY
Identify the 3 to 5 strongest themes across today's notes. Make them specific, not generic. For each one, explain the underlying shift it points to and reference the relevant items.

🔁 RECURRING SIGNALS
Look at the recurring tags and recent saves. Call out what keeps coming back across multiple days. Be specific — name the pattern and what it means. Skip this section if nothing is genuinely recurring.

🔥 MOST INTERESTING POSTS
Pick the 3 to 5 most notable individual items. For each one, explain both what it was about and why it stood out: novelty, usefulness, strategic signal, or counter-trend.

🛠 TOOLS WORTH EXPLORING
List the most promising tools, models, products, or resources from today's notes. Focus on practical relevance.

🧠 KEY IDEAS EMERGING
Extract the deeper shifts, tensions, or patterns underneath today's notes. This section should feel like synthesis, not summary.

➡️ ONE THING TO FOLLOW UP TOMORROW
Give one concrete, high-leverage next step.

Style requirements:
- Be concise but insightful.
- Do not summarise every item.
- Prioritise quality over completeness.
- Use references to actual items.
- Make the digest feel curated.
""",
            ),
        ]
    )

    chain = prompt | llm | StrOutputParser()

    print("🌙 Generating evening digest...")
    digest = chain.invoke(
        {
            "date": date_str,
            "notes": notes_content,
            "trend_context": trend_context,
            "recent": recent_context,
        }
    )

    # Save digest to database
    save_daily_digest(
        digest, top_trends=list(recurring_tags.keys()) if recurring_tags else None
    )

    # Generate HTML (remedy data fetched inside function)
    html = generate_evening_html(digest, saves, notes, date_str)

    with open(
        "/Users/francescawright/Documents/AIBriefing/evening_digest.html", "w"
    ) as f:
        f.write(html)

    print("✅ Evening digest saved!")
    os.system("open /Users/francescawright/Documents/AIBriefing/evening_digest.html")

    # Send Telegram notification
    try:
        import requests as _requests

        token = os.getenv("TELEGRAM_BOT_TOKEN")
        chat_id = os.getenv("TELEGRAM_USER_ID")
        stats = get_action_stats(days=7)
        unacted = get_unacted_saves_count()
        action_line = f"Acted on {stats['acted']}/{stats['saves']} saves this week."
        unacted_line = (
            f" {unacted} still awaiting action." if unacted > 0 else " All caught up!"
        )

        # Get pending remedy count
        try:
            from remedies import get_remedy_count

            pending_remedies = get_remedy_count()
            remedy_line = (
                f" 🩺 {pending_remedies} pending remedies." if pending_remedies else ""
            )
        except Exception:
            remedy_line = ""

        msg = (
            f"🌙 *Evening Digest ready* — {date_str}\n\n"
            f"Saved {len(saves)} thing{'s' if len(saves) != 1 else ''} today.\n"
            f"{action_line}{unacted_line}{remedy_line}\n\n"
            f"Use /acted N to mark items done."
        )
        _requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"},
            timeout=10,
        )
        print("✅ Telegram notification sent!")
    except Exception as e:
        print(f"⚠️ Telegram notification failed: {e}")

    # Generate learning path for top recurring tag
    if recurring_tags:
        top_tag = max(recurring_tags.items(), key=lambda x: x[1])[0]
        print(f"\n📚 Generating learning path for: {top_tag}")
        path = generate_learning_path(top_tag)
        if path and "error" not in path:
            print(f"✅ Learning path generated for '{top_tag}'")
            print_trend_path(path, top_tag)
        else:
            print(f"⚠️ Could not generate learning path for '{top_tag}'")

    return digest


def generate_evening_html(digest_text, saves, notes, date_str):
    import markdown
    import asyncio

    # Get remedies data
    try:
        from remedies import get_pending_remedies, get_remedy_count

        pending_count = get_remedy_count()
        all_remedies = get_pending_remedies()
        remedies = all_remedies[:5]

        # Bot remedies (auto-detected)
        bot_remedies = [r for r in all_remedies if r.get("session_type") == "bot"]
    except Exception:
        pending_count = 0
        remedies = []
        bot_remedies = []

    # Get clinic data (today's diagnoses and failure breakdown)
    clinic_card_html = ""
    try:
        from clinic_reader import get_todays_diagnosis_runs, get_failure_type_breakdown

        today_diagnoses = asyncio.run(get_todays_diagnosis_runs())
        failure_breakdown = asyncio.run(get_failure_type_breakdown(days=1))

        if today_diagnoses or failure_breakdown:
            diagnosis_items = ""
            for d in today_diagnoses[:5]:
                agent = d.get("agent_name", "Unknown")
                failure_type = d.get("failure_type", "unknown")
                ailment = d.get("ailment_name", "Unclassified")
                diagnosis_items += f"""
            <div class="save-item">
                <p class="save-content"><strong>{agent}</strong> · {failure_type}</p>
                <p class="save-content"><em>{ailment}</em></p>
            </div>"""

            breakdown_str = " · ".join(
                [f"{k}: {v}" for k, v in list(failure_breakdown.items())[:3]]
            ) if failure_breakdown else "No failures today"

            clinic_card_html = f"""
        <div class="glass-card">
            <p class="card-label">🩺 Self-Referrals (Today)</p>
            <p style="margin-bottom:8px;color:var(--text-muted);font-size:12px">{breakdown_str}</p>
            {diagnosis_items}
        </div>"""
    except Exception as e:
        # Silently skip if clinic data unavailable
        pass

    # Build remedy card HTML
    if pending_count > 0:
        remedy_items = ""
        for r in remedies:
            steps = r.get("treatment_steps", [])
            # Handle both dict and list formats for treatment_steps
            if isinstance(steps, dict):
                steps = list(steps.values())
            step_preview = ", ".join(steps[:2]) if steps else "No steps"
            badge = (
                ' <span style="background:#00d4ff22;padding:2px 6px;border-radius:4px;font-size:10px">🤖 auto</span>'
                if r.get("session_type") == "bot"
                else ""
            )
            remedy_items += f"""
            <div class="save-item">
                <p class="save-content"><strong>{r["agent_name"]}</strong>{badge} · {r["therapy"]}</p>
                <p class="save-content"><em>{r["ailment"]}</em></p>
                <p class="save-content" style="color:var(--text-muted)">{step_preview}</p>
            </div>"""
        remedy_card_html = f"""
        <div class="glass-card">
            <p class="card-label">🩺 Agent Health</p>
            <p style="margin-bottom:16px"><strong>{pending_count}</strong> pending remedy{"s" if pending_count != 1 else ""} awaiting review. Run <code>/remedies</code> to review.</p>
            {remedy_items}
        </div>"""
    else:
        remedy_card_html = ""

    digest_html = markdown.markdown(digest_text)

    saves_html = ""
    for save in saves:
        preview = save.content[:200].replace("\n", " ") if save.content else ""
        saves_html += f"""
        <div class="save-item">
            <p class="save-content">{preview}</p>
            {f'<a href="{save.url}" target="_blank" class="save-url">🔗 Open link</a>' if save.url else ""}
            <span class="save-time">{save.created_at.strftime("%H:%M")}</span>
        </div>"""

    # Build a lookup of save id -> url for linking notes
    save_url_map = {s.id: s.url for s in saves if s.url}

    notes_html = ""
    for note in notes:
        if note.get("signal_level") == "low":
            signal_badge = '<span style="color:#666;font-size:10px">⚠️ low signal</span>'
        else:
            signal_badge = ""
        tags = ", ".join(note.get("tags", [])) if note.get("tags") else "none"
        save_id = note.get("save_id")
        url = save_url_map.get(save_id, "")
        link_html = (
            f'<a href="{url}" target="_blank" class="save-url">🔗 Open original</a>'
            if url
            else ""
        )
        notes_html += f"""
        <div class="save-item">
            <p class="save-content"><strong>#{note.get("item_number")} · {note.get("title", "Untitled")}</strong> {signal_badge}</p>
            <p class="save-content">{note.get("summary", "")}</p>
            <p class="save-content"><em>Why interesting:</em> {note.get("why_interesting", "")}</p>
            <p class="save-content"><em>Tags:</em> {tags}</p>
            {link_html}
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🌙 Evening Digest — {date_str}</title>
    <link href="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400;0,700;1,400&family=DM+Sans:wght@300;400;500&display=swap" rel="stylesheet">
    <style>
        :root {{
            --bg: #0f0a14;
            --glass: rgba(30,15,40,0.6);
            --glass-border: rgba(255,110,180,0.15);
            --text: #f5e6f0;
            --text-muted: #9e7aaa;
            --accent: #ff6eb4;
            --blob1: #2d0f2e;
            --blob2: #1f0a2a;
            --blob3: #3d1545;
        }}

        * {{ margin: 0; padding: 0; box-sizing: border-box; }}

        body {{
            font-family: 'DM Sans', sans-serif;
            background: var(--bg);
            color: var(--text);
            min-height: 100vh;
        }}

        .bg-blobs {{
            position: fixed;
            inset: 0;
            z-index: 0;
            overflow: hidden;
            pointer-events: none;
        }}

        .blob {{
            position: absolute;
            border-radius: 50%;
            filter: blur(80px);
            opacity: 0.4;
            animation: float 8s ease-in-out infinite;
        }}

        .blob-1 {{ width: 500px; height: 500px; background: var(--blob1); top: -100px; left: -100px; }}
        .blob-2 {{ width: 400px; height: 400px; background: var(--blob2); top: 40%; right: -80px; animation-delay: 3s; }}
        .blob-3 {{ width: 350px; height: 350px; background: var(--blob3); bottom: -80px; left: 30%; animation-delay: 6s; }}

        @keyframes float {{
            0%, 100% {{ transform: translateY(0px); }}
            50% {{ transform: translateY(-30px); }}
        }}

        .container {{
            position: relative;
            z-index: 1;
            max-width: 900px;
            margin: 0 auto;
            padding: 40px 24px;
        }}

        header {{ margin-bottom: 48px; }}

        h1 {{
            font-family: 'Playfair Display', serif;
            font-size: 48px;
            font-weight: 700;
            background: linear-gradient(135deg, #ff6eb4, #c850c0);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            line-height: 1.1;
        }}

        .date-badge {{
            margin-top: 8px;
            font-size: 13px;
            color: var(--text-muted);
            letter-spacing: 1px;
            text-transform: uppercase;
        }}

        .glass-card {{
            background: var(--glass);
            border: 1px solid var(--glass-border);
            backdrop-filter: blur(20px);
            border-radius: 24px;
            padding: 32px;
            margin-bottom: 24px;
        }}

        .card-label {{
            font-size: 11px;
            font-weight: 500;
            letter-spacing: 3px;
            text-transform: uppercase;
            color: var(--accent);
            margin-bottom: 16px;
        }}

        .digest-content h1,
        .digest-content h2,
        .digest-content h3 {{
            font-family: 'Playfair Display', serif;
            color: var(--accent);
            margin: 24px 0 12px;
            font-size: 18px;
        }}

        .digest-content p {{ margin-bottom: 12px; line-height: 1.8; }}

        .digest-content ul, .digest-content ol {{
            padding-left: 0;
            list-style: none;
            margin-bottom: 16px;
        }}

        .digest-content li {{
            padding-left: 24px;
            position: relative;
            margin-bottom: 8px;
            line-height: 1.7;
        }}

        .digest-content ul li::before {{
            content: "🌙";
            position: absolute;
            left: 0;
            font-size: 12px;
        }}

        .digest-content strong {{ color: var(--accent); }}

        .save-item {{
            background: rgba(255,110,180,0.05);
            border: 1px solid var(--glass-border);
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 12px;
        }}

        .save-content {{ font-size: 14px; line-height: 1.6; margin-bottom: 8px; }}
        .save-url {{ color: var(--accent); font-size: 12px; text-decoration: none; }}
        .save-time {{ font-size: 11px; color: var(--text-muted); display: block; margin-top: 8px; }}

        footer {{
            text-align: center;
            padding: 40px 0 20px;
            font-size: 12px;
            color: var(--text-muted);
        }}
    </style>
</head>
<body>
    <div class="bg-blobs">
        <div class="blob blob-1"></div>
        <div class="blob blob-2"></div>
        <div class="blob blob-3"></div>
    </div>
    <div class="container">
        <header>
            <h1>🌙 Your Evening<br><em>Digest</em></h1>
            <p class="date-badge">📅 {date_str}</p>
        </header>

        <div class="glass-card">
            <p class="card-label">✦ Tonight's Analysis</p>
            <div class="digest-content">{digest_html}</div>
        </div>

        <div class="glass-card">
            <p class="card-label">✦ Structured Notes</p>
            {notes_html}
        </div>

        <div class="glass-card">
            <p class="card-label">✦ What You Saved Today</p>
            {saves_html}
        </div>

        {clinic_card_html}

        {remedy_card_html}

        <footer>Made with 💗 · Powered by LangChain + Groq · {date_str}</footer>
    </div>
</body>
</html>"""


if __name__ == "__main__":
    from pathlib import Path
    import time

    # Run once per day, but only in the evening window (21:00–23:59)
    lock_file = Path(__file__).parent / ".last_evening_digest"
    today = datetime.now().strftime("%Y-%m-%d")
    now_hour = datetime.now().hour

    if lock_file.exists() and lock_file.read_text().strip() == today:
        print(f"Evening digest already ran today ({today}), skipping.")
        exit(0)

    if now_hour < 21:
        print(
            f"Too early for evening digest (it's {now_hour}:00 — waiting until 21:00), skipping."
        )
        exit(0)

    # Wait for network in case this fired right on wake
    for attempt in range(6):
        try:
            import requests as _r

            _r.get("https://www.google.com", timeout=5)
            break
        except Exception:
            print(f"  Network not ready, waiting 10s... ({attempt + 1}/6)")
            time.sleep(10)

    # Retry logic for rate limits and transient errors
    from groq import RateLimitError

    max_retries = 3
    base_delay = 5

    for retry_num in range(max_retries):
        try:
            generate_evening_digest()
            lock_file.write_text(today)
            print(f"✅ Evening digest completed and saved.")
            break
        except RateLimitError as e:
            if retry_num < max_retries - 1:
                delay = base_delay * (2**retry_num)
                print(
                    f"⚠️ Rate limit hit (attempt {retry_num + 1}/{max_retries}), retrying in {delay}s..."
                )
                time.sleep(delay)
            else:
                print(
                    f"❌ Rate limit exceeded after {max_retries} attempts. Giving up."
                )
                raise
        except Exception as e:
            print(f"❌ Error generating evening digest: {e}")
            raise
